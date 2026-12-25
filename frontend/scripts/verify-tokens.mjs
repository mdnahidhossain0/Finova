// Compares the wallet's reviewed token list with the live contracts.
// Usage: npm run verify:tokens   (set ALCHEMY_API_KEY to use your own endpoint)
import { createPublicClient, erc20Abi, http } from "viem";

import { CURATED_TOKENS } from "../src/assets/tokens.ts";

const ALCHEMY = {
  1: "eth-mainnet", 10: "opt-mainnet", 56: "bnb-mainnet", 137: "polygon-mainnet",
  8453: "base-mainnet", 42161: "arb-mainnet", 11155111: "eth-sepolia",
};
const PUBLIC = {
  1: "https://ethereum-rpc.publicnode.com",
  10: "https://optimism-rpc.publicnode.com",
  56: "https://bsc-rpc.publicnode.com",
  137: "https://polygon-bor-rpc.publicnode.com",
  8453: "https://base-rpc.publicnode.com",
  42161: "https://arbitrum-one-rpc.publicnode.com",
  11155111: "https://ethereum-sepolia-rpc.publicnode.com",
};
const key = process.env.ALCHEMY_API_KEY;
const rpc = (chainId) => (key ? `https://${ALCHEMY[chainId]}.g.alchemy.com/v2/${key}` : PUBLIC[chainId]);
// Bridged or legacy contracts report a symbol that differs from the common ticker.
const SYMBOL_ALIASES = { USDT: ["USDT", "USDT0", "USD₮0", "USD₮"], USDC: ["USDC"], DAI: ["DAI"], LINK: ["LINK"] };

let failures = 0;
for (const token of CURATED_TOKENS) {
  const client = createPublicClient({ transport: http(rpc(token.chainId), { timeout: 15_000 }) });
  try {
    const [chainId, symbol, decimals] = await Promise.all([
      client.getChainId(),
      client.readContract({ address: token.address, abi: erc20Abi, functionName: "symbol" }),
      client.readContract({ address: token.address, abi: erc20Abi, functionName: "decimals" }),
    ]);
    const ok = chainId === token.chainId && decimals === token.decimals && (SYMBOL_ALIASES[token.symbol] ?? [token.symbol]).includes(symbol);
    if (!ok) failures += 1;
    console.log(`${ok ? "ok  " : "FAIL"} chain ${String(token.chainId).padEnd(9)} ${token.symbol.padEnd(5)} ${token.address} on-chain: ${symbol} / ${decimals} decimals`);
  } catch (error) {
    failures += 1;
    console.log(`FAIL chain ${token.chainId} ${token.symbol} ${token.address}: ${error.shortMessage ?? error.message}`);
  }
}
console.log(failures === 0 ? `\nAll ${CURATED_TOKENS.length} tokens match their contracts.` : `\n${failures} token(s) need attention.`);
process.exit(failures === 0 ? 0 : 1);
