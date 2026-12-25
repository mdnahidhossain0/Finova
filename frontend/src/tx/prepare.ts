import { type Address, type Hash, type Hex, type PublicClient, encodeFunctionData, erc20Abi } from "viem";
import type { LocalAccount } from "viem/accounts";
import { publicActionsL2 } from "viem/op-stack";

import type { ChainRegistry } from "../chains/registry";
import { type FeeQuote, type FeeTier, type FeeTierName, maxGasPrice, quoteFees } from "../chains/fees";
import { WalletError } from "../lib/errors";
import { formatAmount } from "../lib/format";

export interface TxRequest {
  from: Address;
  to?: Address;
  value: bigint;
  data?: Hex;
}

export interface PreparedTx {
  chainId: number;
  from: Address;
  to?: Address;
  value: bigint;
  data?: Hex;
  gas: bigint;
  nonce: number;
  fee: FeeTier;
  /** L1 data fee charged by OP-stack rollups on top of L2 gas (0 elsewhere). */
  l1Fee: bigint;
  /** Typical cost at current prices. */
  expectedNetworkFee: bigint;
  /** The most this transaction can cost in network fees. */
  maxNetworkFee: bigint;
}

export function erc20TransferData(to: Address, amount: bigint): Hex {
  return encodeFunctionData({ abi: erc20Abi, functionName: "transfer", args: [to, amount] });
}

async function estimateL1Fee(client: PublicClient, request: TxRequest): Promise<bigint> {
  const l2 = client.extend(publicActionsL2()) as unknown as {
    estimateL1Fee: (args: { account: Address; to?: Address; value: bigint; data?: Hex }) => Promise<bigint>;
  };
  const fee = await l2.estimateL1Fee({ account: request.from, to: request.to, value: request.value, data: request.data });
  // The L1 fee moves with Ethereum's gas price between estimate and inclusion.
  return (fee * 125n) / 100n;
}

export interface PrepareOptions {
  tier: FeeTierName;
  /** Reuse a nonce (speed up / cancel) instead of taking the next one. */
  nonce?: number;
  /** Fee override, used when replacing a pending transaction. */
  fee?: FeeTier;
  /** Gas limit requested by a dApp; the larger of this and our own estimate is used. */
  gasHint?: bigint;
}

export async function prepareTx(
  registry: ChainRegistry,
  chainId: number,
  request: TxRequest,
  options: PrepareOptions,
): Promise<{ prepared: PreparedTx; quote: FeeQuote }> {
  const chain = registry.get(chainId);
  const client = registry.client(chainId);
  const hasData = Boolean(request.data && request.data !== "0x");

  const [estimated, quote, pendingNonce, balance, l1Fee] = await Promise.all([
    client.estimateGas({ account: request.from, to: request.to, value: request.value, data: request.data }),
    quoteFees(client, chain),
    options.nonce !== undefined ? Promise.resolve(options.nonce) : client.getTransactionCount({ address: request.from, blockTag: "pending" }),
    client.getBalance({ address: request.from }),
    chain.opStack ? estimateL1Fee(client, request) : Promise.resolve(0n),
  ]);

  // Contract execution can use more gas than simulated if state changes before inclusion.
  let gas = hasData || !request.to ? (estimated * 120n) / 100n : estimated;
  if (options.gasHint && options.gasHint > gas) gas = options.gasHint;

  const fee = options.fee ?? quote.tiers[options.tier];
  const maxNetworkFee = gas * maxGasPrice(fee) + l1Fee;
  const expectedNetworkFee = gas * fee.expectedGasPrice + l1Fee;

  if (balance < request.value + maxNetworkFee) {
    const short = request.value + maxNetworkFee - balance;
    throw new WalletError(
      `Not enough ${chain.nativeSymbol} for this transaction and its network fee. You need about ${formatAmount(short, 18)} ${chain.nativeSymbol} more.`,
      "insufficient_funds",
    );
  }

  return {
    quote,
    prepared: { chainId, from: request.from, to: request.to, value: request.value, data: request.data, gas, nonce: pendingNonce, fee, l1Fee, expectedNetworkFee, maxNetworkFee },
  };
}

/** Largest native amount that can be sent after reserving the worst-case network fee. */
export async function maxSendableNative(registry: ChainRegistry, chainId: number, from: Address, to: Address, tier: FeeTierName): Promise<bigint> {
  const chain = registry.get(chainId);
  const client = registry.client(chainId);
  const [gas, quote, balance, l1Fee] = await Promise.all([
    client.estimateGas({ account: from, to, value: 0n }),
    quoteFees(client, chain),
    client.getBalance({ address: from }),
    chain.opStack ? estimateL1Fee(client, { from, to, value: 1n }) : Promise.resolve(0n),
  ]);
  const reserve = gas * maxGasPrice(quote.tiers[tier]) + l1Fee;
  return balance > reserve ? balance - reserve : 0n;
}

/** Signs locally and submits the raw transaction. The key never leaves `signer`. */
export async function signAndBroadcast(registry: ChainRegistry, prepared: PreparedTx, signer: LocalAccount): Promise<Hash> {
  if (signer.address !== prepared.from) throw new WalletError("The signing key does not match the sending account.");
  const common = { chainId: prepared.chainId, nonce: prepared.nonce, to: prepared.to, value: prepared.value, data: prepared.data, gas: prepared.gas };
  const serialized =
    prepared.fee.type === "eip1559"
      ? await signer.signTransaction({ ...common, type: "eip1559", maxFeePerGas: prepared.fee.maxFeePerGas, maxPriorityFeePerGas: prepared.fee.maxPriorityFeePerGas })
      : await signer.signTransaction({ ...common, type: "legacy", gasPrice: prepared.fee.gasPrice });
  return registry.client(prepared.chainId).sendRawTransaction({ serializedTransaction: serialized });
}
