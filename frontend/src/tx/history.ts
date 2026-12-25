import { type Address, type Hash, type PublicClient, getAddress, hexToBigInt, hexToNumber, isAddress, isHex } from "viem";

import { sanitizeTokenText } from "../assets/tokens";
import { formatAmount } from "../lib/format";

export interface HistoryEntry {
  id: string;
  hash: Hash;
  chainId: number;
  direction: "in" | "out" | "self";
  from: Address;
  to: Address | null;
  asset: string;
  tokenAddress?: Address;
  amount: string;
  category: "external" | "erc20" | "internal";
  blockNumber: number;
  timestamp?: number;
  /** Token is not in the reviewed/added list, so the symbol could be impersonating a real asset. */
  unverifiedToken: boolean;
  /** Zero-value transfers are the usual vehicle for address-poisoning scams. */
  zeroValue: boolean;
}

export interface AlchemyTransfer {
  category: string;
  blockNum: string;
  from: string;
  to: string | null;
  value: number | null;
  asset: string | null;
  uniqueId: string;
  hash: string;
  rawContract?: { value: string | null; address: string | null; decimal: string | null };
  metadata?: { blockTimestamp?: string };
}

export function normalizeTransfers(
  transfers: AlchemyTransfer[],
  owner: Address,
  chainId: number,
  nativeSymbol: string,
  trustedTokens: Set<string>,
): HistoryEntry[] {
  const entries = new Map<string, HistoryEntry>();
  for (const transfer of transfers) {
    if (!["external", "erc20", "internal"].includes(transfer.category)) continue;
    if (!isHex(transfer.hash) || !isAddress(transfer.from, { strict: false })) continue;
    const from = getAddress(transfer.from);
    const to = transfer.to && isAddress(transfer.to, { strict: false }) ? getAddress(transfer.to) : null;
    const isToken = transfer.category === "erc20";
    const tokenAddress = isToken && transfer.rawContract?.address && isAddress(transfer.rawContract.address, { strict: false }) ? getAddress(transfer.rawContract.address) : undefined;
    if (isToken && !tokenAddress) continue;

    const rawValue = transfer.rawContract?.value && isHex(transfer.rawContract.value) ? hexToBigInt(transfer.rawContract.value) : null;
    const decimals = isToken ? (transfer.rawContract?.decimal && isHex(transfer.rawContract.decimal) ? hexToNumber(transfer.rawContract.decimal) : null) : 18;
    let amount: string;
    if (rawValue !== null && decimals !== null && decimals <= 36) amount = formatAmount(rawValue, decimals);
    else if (typeof transfer.value === "number") amount = String(transfer.value);
    else amount = "unknown amount";

    const direction = from === owner && to === owner ? "self" : from === owner ? "out" : "in";
    entries.set(transfer.uniqueId, {
      id: transfer.uniqueId,
      hash: transfer.hash,
      chainId,
      direction,
      from,
      to,
      asset: isToken ? sanitizeTokenText(transfer.asset, 12) || "Unknown token" : nativeSymbol,
      tokenAddress,
      amount,
      category: transfer.category as HistoryEntry["category"],
      blockNumber: isHex(transfer.blockNum) ? hexToNumber(transfer.blockNum) : 0,
      timestamp: transfer.metadata?.blockTimestamp ? Date.parse(transfer.metadata.blockTimestamp) || undefined : undefined,
      unverifiedToken: isToken && !trustedTokens.has(`${chainId}:${tokenAddress!.toLowerCase()}`),
      zeroValue: rawValue !== null ? rawValue === 0n : transfer.value === 0,
    });
  }
  return [...entries.values()].sort((a, b) => b.blockNumber - a.blockNumber || a.id.localeCompare(b.id));
}

type RawRequest = (args: { method: string; params: unknown[] }) => Promise<unknown>;

/** Confirmed transfers in and out of `owner`, newest first, from the provider's indexer. */
export async function fetchHistory(
  client: PublicClient,
  chainId: number,
  owner: Address,
  nativeSymbol: string,
  trustedTokens: Set<string>,
  limit = 50,
): Promise<HistoryEntry[]> {
  const request = client.request as unknown as RawRequest;
  const base = {
    fromBlock: "0x0",
    toBlock: "latest",
    category: ["external", "erc20"],
    withMetadata: true,
    excludeZeroValue: false,
    maxCount: `0x${limit.toString(16)}`,
    order: "desc",
  };
  const [outgoing, incoming] = (await Promise.all([
    request({ method: "alchemy_getAssetTransfers", params: [{ ...base, fromAddress: owner }] }),
    request({ method: "alchemy_getAssetTransfers", params: [{ ...base, toAddress: owner }] }),
  ])) as Array<{ transfers?: AlchemyTransfer[] }>;
  return normalizeTransfers([...(outgoing?.transfers ?? []), ...(incoming?.transfers ?? [])], owner, chainId, nativeSymbol, trustedTokens).slice(0, limit);
}
