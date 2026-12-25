import { type Address, getAddress } from "viem";

export interface Token {
  chainId: number;
  address: Address;
  symbol: string;
  name: string;
  decimals: number;
  /** In the wallet's reviewed list (or added by the user), as opposed to auto-discovered. */
  trusted: boolean;
  source: "curated" | "custom" | "discovered";
}

type Curated = [chainId: number, address: string, symbol: string, name: string, decimals: number];

/**
 * Reviewed stablecoin contracts. Addresses are EIP-55 checksummed (a typo
 * fails `getAddress` in the unit tests) and `npm run verify:tokens` compares
 * symbol and decimals with the live contracts.
 */
const CURATED: Curated[] = [
  [1, "0xdAC17F958D2ee523a2206206994597C13D831ec7", "USDT", "Tether USD", 6],
  [1, "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "USDC", "USD Coin", 6],
  [1, "0x6B175474E89094C44Da98b954EedeAC495271d0F", "DAI", "Dai Stablecoin", 18],
  [10, "0x94b008aA00579c1307B0EF2c499aD98a8ce58e58", "USDT", "Tether USD", 6],
  [10, "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85", "USDC", "USD Coin", 6],
  [10, "0xDA10009cBd5D07dd0CeCc66161FC93D7c9000da1", "DAI", "Dai Stablecoin", 18],
  [56, "0x55d398326f99059fF775485246999027B3197955", "USDT", "Tether USD", 18],
  [56, "0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d", "USDC", "USD Coin", 18],
  [56, "0x1AF3F329e8BE154074D8769D1FFa4eE058B1DBc3", "DAI", "Dai Token", 18],
  [137, "0xc2132D05D31c914a87C6611C10748AEb04B58e8F", "USDT", "Tether USD", 6],
  [137, "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359", "USDC", "USD Coin", 6],
  [137, "0x8f3Cf7ad23Cd3CaDbD9735AFf958023239c6A063", "DAI", "Dai Stablecoin", 18],
  [8453, "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", "USDC", "USD Coin", 6],
  [8453, "0xfde4C96c8593536E31F229EA8f37b2ADa2699bb2", "USDT", "Tether USD", 6],
  [8453, "0x50c5725949A6F0c72E6C4a641F24049A917DB0Cb", "DAI", "Dai Stablecoin", 18],
  [42161, "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9", "USDT", "Tether USD", 6],
  [42161, "0xaf88d065e77c8cC2239327C5EDb3A432268e5831", "USDC", "USD Coin", 6],
  [42161, "0xDA10009cBd5D07dd0CeCc66161FC93D7c9000da1", "DAI", "Dai Stablecoin", 18],
  [11155111, "0x1c7D4B196Cb0C7B01d743Fbc6116a902379C7238", "USDC", "USD Coin (test)", 6],
  [11155111, "0x779877A7B0D9E8603169DdbD7836e478b4624789", "LINK", "Chainlink (test)", 18],
];

export const CURATED_TOKENS: Token[] = CURATED.map(([chainId, address, symbol, name, decimals]) => ({
  chainId,
  address: getAddress(address),
  symbol,
  name,
  decimals,
  trusted: true,
  source: "curated",
}));

export function curatedTokens(chainId: number): Token[] {
  return CURATED_TOKENS.filter((token) => token.chainId === chainId);
}

export function tokenKey(token: Pick<Token, "chainId" | "address">): string {
  return `${token.chainId}:${token.address.toLowerCase()}`;
}

/** Display-safe token text: discovered tokens can carry phishing URLs or control characters in their names. */
export function sanitizeTokenText(text: string | null | undefined, maxLength: number): string {
  return (text ?? "")
    .replace(/[\u0000-\u001f\u007f-\u009f​-‏‪-‮⁦-⁩]/g, "")
    .trim()
    .slice(0, maxLength);
}

export function looksLikeSpam(symbol: string, name: string): boolean {
  const text = `${symbol} ${name}`.toLowerCase();
  return /https?:|www\.|\.(com|io|org|net|xyz|app|finance|gift|claim)\b|claim|airdrop|reward|visit|voucher|\$\s?\d/.test(text);
}
