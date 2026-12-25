/**
 * Read-only checks of the wallet's chain code against real networks.
 * Run with: LIVE_RPC=1 npx vitest run src/live.test.ts
 * Nothing is signed or broadcast.
 */
import { describe, expect, it } from "vitest";
import { type PublicClient, createPublicClient, erc20Abi, getAddress, http, parseAbiItem } from "viem";
import { arbitrum, base, bsc, mainnet, optimism, polygon } from "viem/chains";

import { loadPortfolio } from "./assets/portfolio";
import { curatedTokens } from "./assets/tokens";
import type { ChainRegistry } from "./chains/registry";
import { quoteFees } from "./chains/fees";
import type { ChainConfig } from "./config";
import { erc20TransferData, prepareTx } from "./tx/prepare";

const LIVE = process.env.LIVE_RPC === "1";
const NETWORKS = [
  { chain: mainnet, rpc: "https://ethereum-rpc.publicnode.com", feeModel: "eip1559", opStack: false },
  { chain: optimism, rpc: "https://optimism-rpc.publicnode.com", feeModel: "eip1559", opStack: true },
  { chain: bsc, rpc: "https://bsc-rpc.publicnode.com", feeModel: "legacy", opStack: false },
  { chain: polygon, rpc: "https://polygon-bor-rpc.publicnode.com", feeModel: "eip1559", opStack: false },
  { chain: base, rpc: "https://base-rpc.publicnode.com", feeModel: "eip1559", opStack: true },
  { chain: arbitrum, rpc: "https://arbitrum-one-rpc.publicnode.com", feeModel: "eip1559", opStack: false },
] as const;
// A large exchange hot wallet with native coins and stablecoins on every network above.
const HOLDER = getAddress("0xF977814e90dA44bFA03b6295A0616a897441aceC");
const RECIPIENT = getAddress("0x000000000000000000000000000000000000dEaD");

const clients = new Map<number, PublicClient>();
const configs = new Map<number, ChainConfig>();
for (const { chain, rpc, feeModel, opStack } of NETWORKS) {
  clients.set(chain.id, createPublicClient({ chain, transport: http(rpc, { timeout: 20_000, retryCount: 2 }) }) as PublicClient);
  configs.set(chain.id, { id: chain.id, name: chain.name, shortName: "", nativeSymbol: chain.nativeCurrency.symbol, nativeName: chain.nativeCurrency.name, explorerUrl: "", feeModel, opStack, testnet: false });
}
const registry = { get: (id: number) => configs.get(id)!, client: (id: number) => clients.get(id)! } as unknown as ChainRegistry;

describe.skipIf(!LIVE).each(NETWORKS.map((network) => [network.chain.name, network.chain.id] as const))("%s (live)", (_name, chainId) => {
  it("reads balances of the native coin and reviewed tokens", async () => {
    const portfolio = await loadPortfolio(clients.get(chainId)!, chainId, HOLDER, [], new Map(), { discover: false });
    expect(portfolio.blockNumber).toBeGreaterThan(0n);
    expect(portfolio.native).toBeGreaterThan(0n);
    expect(portfolio.unreadable).toEqual([]);
    expect(portfolio.tokens.length).toBe(curatedTokens(chainId).length);
    console.log(`[${chainId}] block ${portfolio.blockNumber} native ${portfolio.native} tokens ${portfolio.tokens.map((t) => `${t.token.symbol}=${t.balance}`).join(" ")}`);
  });

  it("quotes ordered fee tiers", async () => {
    const { tiers } = await quoteFees(clients.get(chainId)!, configs.get(chainId)!);
    expect(tiers.slow.expectedGasPrice).toBeGreaterThan(0n);
    expect(tiers.fast.expectedGasPrice).toBeGreaterThanOrEqual(tiers.slow.expectedGasPrice);
    expect(tiers.normal.type).toBe(configs.get(chainId)!.feeModel);
  });

  it("estimates a native transfer, including the L1 data fee on OP-stack chains", async () => {
    const { prepared } = await prepareTx(registry, chainId, { from: HOLDER, to: RECIPIENT, value: 1n }, { tier: "normal" });
    expect(prepared.gas).toBeGreaterThanOrEqual(21_000n);
    expect(prepared.maxNetworkFee).toBeGreaterThanOrEqual(prepared.expectedNetworkFee);
    if (configs.get(chainId)!.opStack) expect(prepared.l1Fee).toBeGreaterThan(0n);
    else expect(prepared.l1Fee).toBe(0n);
    console.log(`[${chainId}] native send gas ${prepared.gas} expected fee ${prepared.expectedNetworkFee} wei, l1 ${prepared.l1Fee}`);
  });

  it("estimates an ERC-20 transfer against the real token contract", async () => {
    const client = clients.get(chainId)!;
    let from = HOLDER;
    let token = (await loadPortfolio(client, chainId, HOLDER, [], new Map(), { discover: false })).tokens.find((item) => item.balance > 0n)?.token;
    if (!token) {
      // Fall back to whoever received the first reviewed token in recent blocks.
      token = curatedTokens(chainId)[0]!;
      const latest = await client.getBlockNumber();
      const logs = await client.getLogs({ address: token.address, event: parseAbiItem("event Transfer(address indexed from, address indexed to, uint256 value)"), fromBlock: latest - 50n, toBlock: latest });
      for (const log of logs.reverse()) {
        const candidate = log.args.to!;
        const [balance, code, gasMoney] = await Promise.all([
          client.readContract({ address: token.address, abi: erc20Abi, functionName: "balanceOf", args: [candidate] }),
          client.getCode({ address: candidate }),
          client.getBalance({ address: candidate }),
        ]);
        if (balance > 0n && (!code || code === "0x") && gasMoney > 10n ** 15n) { from = candidate; break; }
      }
      expect(from, "found a funded token holder").not.toBe(HOLDER);
    }
    const { prepared } = await prepareTx(
      registry, chainId,
      { from, to: token.address, value: 0n, data: erc20TransferData(RECIPIENT, 1n) },
      { tier: "normal" },
    );
    console.log(`[${chainId}] ${token.symbol} transfer gas ${prepared.gas}`);
    expect(prepared.gas).toBeGreaterThan(21_000n);
  });

  it("refuses a send larger than the balance with a clear reason", async () => {
    const balance = await clients.get(chainId)!.getBalance({ address: RECIPIENT });
    await expect(prepareTx(registry, chainId, { from: RECIPIENT, to: HOLDER, value: balance + 10n ** 30n }, { tier: "normal" })).rejects.toThrow();
  });
});
