import type { PublicClient } from "viem";

import type { ChainConfig } from "../config";

export type FeeTierName = "slow" | "normal" | "fast";
export const FEE_TIER_NAMES: FeeTierName[] = ["slow", "normal", "fast"];

export type FeeTier =
  | { type: "eip1559"; maxFeePerGas: bigint; maxPriorityFeePerGas: bigint; expectedGasPrice: bigint }
  | { type: "legacy"; gasPrice: bigint; expectedGasPrice: bigint };

export interface FeeQuote {
  tiers: Record<FeeTierName, FeeTier>;
  baseFee?: bigint;
}

function median(values: bigint[]): bigint {
  if (values.length === 0) return 0n;
  const sorted = [...values].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  return sorted[Math.floor(sorted.length / 2)]!;
}

// Head-room over the next block's base fee. The base fee can rise 12.5% per
// block, so a larger multiple keeps a transaction valid through busier blocks.
const BASE_FEE_MULTIPLIER: Record<FeeTierName, bigint> = { slow: 125n, normal: 150n, fast: 200n };

/**
 * Builds slow/normal/fast EIP-1559 fees from `eth_feeHistory`: `baseFees` has
 * one more entry than blocks (the last is the next block's base fee) and each
 * `rewards` row holds the 10th, 50th and 90th percentile tips of that block.
 */
export function computeEip1559Tiers(baseFees: bigint[], rewards: bigint[][]): FeeQuote {
  const baseFee = baseFees.at(-1);
  if (baseFee === undefined) throw new Error("The network returned no fee history.");
  const column = (index: number) => median(rewards.map((row) => row[index] ?? 0n).filter((value) => value > 0n));
  let previous = 1n;
  const tiers = {} as Record<FeeTierName, FeeTier>;
  FEE_TIER_NAMES.forEach((name, index) => {
    const tip = column(index);
    const priority = tip > previous ? tip : previous;
    previous = priority;
    tiers[name] = {
      type: "eip1559",
      maxPriorityFeePerGas: priority,
      maxFeePerGas: (baseFee * BASE_FEE_MULTIPLIER[name]) / 100n + priority,
      expectedGasPrice: baseFee + priority,
    };
  });
  return { tiers, baseFee };
}

const LEGACY_MULTIPLIER: Record<FeeTierName, bigint> = { slow: 100n, normal: 110n, fast: 130n };

export function computeLegacyTiers(gasPrice: bigint): FeeQuote {
  if (gasPrice <= 0n) throw new Error("The network returned no gas price.");
  const tiers = {} as Record<FeeTierName, FeeTier>;
  for (const name of FEE_TIER_NAMES) {
    const price = (gasPrice * LEGACY_MULTIPLIER[name]) / 100n;
    tiers[name] = { type: "legacy", gasPrice: price, expectedGasPrice: price };
  }
  return { tiers };
}

export async function quoteFees(client: PublicClient, chain: ChainConfig): Promise<FeeQuote> {
  if (chain.feeModel === "legacy") return computeLegacyTiers(await client.getGasPrice());
  const history = await client.getFeeHistory({ blockCount: 10, rewardPercentiles: [10, 50, 90] });
  return computeEip1559Tiers(history.baseFeePerGas, history.reward ?? []);
}

export function maxGasPrice(tier: FeeTier): bigint {
  return tier.type === "eip1559" ? tier.maxFeePerGas : tier.gasPrice;
}

/** Raises a fee by at least the 12.5% (rounded up here to 15%) nodes require to replace a pending transaction. */
export function bumpFee(previous: FeeTier, market: FeeTier): FeeTier {
  const bump = (value: bigint) => (value * 115n) / 100n + 1n;
  const larger = (a: bigint, b: bigint) => (a > b ? a : b);
  if (previous.type === "eip1559" && market.type === "eip1559") {
    const maxPriorityFeePerGas = larger(bump(previous.maxPriorityFeePerGas), market.maxPriorityFeePerGas);
    const maxFeePerGas = larger(bump(previous.maxFeePerGas), market.maxFeePerGas);
    return { type: "eip1559", maxPriorityFeePerGas, maxFeePerGas, expectedGasPrice: larger(market.expectedGasPrice, maxPriorityFeePerGas) };
  }
  if (previous.type === "legacy" && market.type === "legacy") {
    const gasPrice = larger(bump(previous.gasPrice), market.gasPrice);
    return { type: "legacy", gasPrice, expectedGasPrice: gasPrice };
  }
  throw new Error("Fee type changed between the original and replacement transaction.");
}
