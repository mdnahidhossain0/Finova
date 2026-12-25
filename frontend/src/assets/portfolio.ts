import { type Address, type PublicClient, erc20Abi, getAddress, hexToBigInt, isAddress } from "viem";

import { describeError } from "../lib/errors";
import { type Token, curatedTokens, looksLikeSpam, sanitizeTokenText, tokenKey } from "./tokens";

export interface TokenBalance {
  token: Token;
  balance: bigint;
  flaggedSpam: boolean;
}

export interface Portfolio {
  chainId: number;
  address: Address;
  native: bigint;
  tokens: TokenBalance[];
  /** Set when automatic token discovery could not run on this network. */
  discoveryNote?: string;
  /** Tracked tokens whose balance could not be read; they are omitted rather than shown as zero. */
  unreadable: string[];
  blockNumber: bigint;
  fetchedAt: number;
}

interface AlchemyTokenBalances {
  tokenBalances?: Array<{ contractAddress: string; tokenBalance: string | null; error?: unknown }>;
}

interface AlchemyTokenMetadata {
  name: string | null;
  symbol: string | null;
  decimals: number | null;
}

type RawRequest = (args: { method: string; params: unknown[] }) => Promise<unknown>;

function raw(client: PublicClient): RawRequest {
  return client.request as unknown as RawRequest;
}

/** Reads symbol, name and decimals straight from a token contract. */
export async function readTokenMetadata(client: PublicClient, chainId: number, addressInput: string): Promise<Token> {
  if (!isAddress(addressInput, { strict: false })) throw new Error("Enter a valid token contract address.");
  const address = getAddress(addressInput);
  const code = await client.getCode({ address });
  if (!code || code === "0x") throw new Error("There is no contract at this address on the selected network.");
  const [symbol, name, decimals] = await client.multicall({
    allowFailure: true,
    contracts: [
      { address, abi: erc20Abi, functionName: "symbol" },
      { address, abi: erc20Abi, functionName: "name" },
      { address, abi: erc20Abi, functionName: "decimals" },
    ],
  });
  if (decimals.status !== "success" || typeof decimals.result !== "number" || decimals.result > 36) {
    throw new Error("This contract does not behave like an ERC-20 token (no decimals).");
  }
  const cleanSymbol = sanitizeTokenText(symbol.status === "success" ? String(symbol.result) : "", 12);
  if (!cleanSymbol) throw new Error("This contract does not report a token symbol.");
  return {
    chainId,
    address,
    symbol: cleanSymbol,
    name: sanitizeTokenText(name.status === "success" ? String(name.result) : cleanSymbol, 40) || cleanSymbol,
    decimals: decimals.result,
    trusted: true,
    source: "custom",
  };
}

async function discoverTokens(
  client: PublicClient,
  chainId: number,
  owner: Address,
  known: Set<string>,
  metadataCache: Map<string, Token>,
): Promise<TokenBalance[]> {
  const response = (await raw(client)({ method: "alchemy_getTokenBalances", params: [owner, "erc20"] })) as AlchemyTokenBalances;
  const candidates = (response.tokenBalances ?? [])
    .filter((item) => item.tokenBalance && !item.error && isAddress(item.contractAddress, { strict: false }))
    .map((item) => ({ address: getAddress(item.contractAddress), balance: hexToBigInt(item.tokenBalance as `0x${string}`) }))
    .filter((item) => item.balance > 0n && !known.has(tokenKey({ chainId, address: item.address })))
    .slice(0, 40);

  const results = await Promise.all(
    candidates.map(async ({ address, balance }): Promise<TokenBalance | null> => {
      const key = tokenKey({ chainId, address });
      let token = metadataCache.get(key);
      if (!token) {
        try {
          const meta = (await raw(client)({ method: "alchemy_getTokenMetadata", params: [address] })) as AlchemyTokenMetadata;
          if (typeof meta.decimals !== "number" || meta.decimals > 36) return null;
          const symbol = sanitizeTokenText(meta.symbol, 12);
          if (!symbol) return null;
          token = { chainId, address, symbol, name: sanitizeTokenText(meta.name, 40) || symbol, decimals: meta.decimals, trusted: false, source: "discovered" };
          metadataCache.set(key, token);
        } catch {
          return null;
        }
      }
      return { token, balance, flaggedSpam: looksLikeSpam(token.symbol, token.name) };
    }),
  );
  return results.filter((item): item is TokenBalance => item !== null);
}

export async function loadPortfolio(
  client: PublicClient,
  chainId: number,
  owner: Address,
  customTokens: Token[],
  metadataCache: Map<string, Token>,
  options: { discover: boolean },
): Promise<Portfolio> {
  const tracked = [...curatedTokens(chainId), ...customTokens.filter((token) => token.chainId === chainId)];
  const unique = [...new Map(tracked.map((token) => [tokenKey(token), token])).values()];
  const known = new Set(unique.map(tokenKey));

  const [native, blockNumber, balances, discovery] = await Promise.all([
    client.getBalance({ address: owner }),
    client.getBlockNumber({ cacheTime: 0 }),
    unique.length > 0
      ? client.multicall({
          allowFailure: true,
          contracts: unique.map((token) => ({ address: token.address, abi: erc20Abi, functionName: "balanceOf" as const, args: [owner] as const })),
        })
      : Promise.resolve([]),
    options.discover
      ? discoverTokens(client, chainId, owner, known, metadataCache).then(
          (tokens) => ({ tokens, note: undefined as string | undefined }),
          (error: unknown) => ({ tokens: [] as TokenBalance[], note: `Automatic token discovery is unavailable on this network (${describeError(error)}). Add tokens by contract address.` }),
        )
      : Promise.resolve({ tokens: [] as TokenBalance[], note: undefined as string | undefined }),
  ]);

  const trackedBalances: TokenBalance[] = [];
  const unreadable: string[] = [];
  unique.forEach((token, index) => {
    const result = balances[index];
    if (result?.status === "success" && typeof result.result === "bigint") trackedBalances.push({ token, balance: result.result, flaggedSpam: false });
    else unreadable.push(token.symbol);
  });

  return {
    chainId,
    address: owner,
    native,
    tokens: [...trackedBalances, ...discovery.tokens],
    discoveryNote: discovery.note,
    unreadable,
    blockNumber,
    fetchedAt: Date.now(),
  };
}
