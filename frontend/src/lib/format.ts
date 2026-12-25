import { type Address, formatUnits, parseUnits } from "viem";

/** Parses a user-typed decimal amount exactly. Rejects anything ambiguous. */
export function parseAmount(input: string, decimals: number): bigint {
  const text = input.trim().replace(/,/g, "");
  if (!/^\d*\.?\d*$/.test(text) || text === "" || text === ".") throw new Error("Enter an amount using digits, for example 0.25.");
  const fraction = text.split(".")[1] ?? "";
  if (fraction.length > decimals) throw new Error(`This asset supports at most ${decimals} decimal places.`);
  const value = parseUnits(text, decimals);
  if (value <= 0n) throw new Error("Enter an amount greater than zero.");
  return value;
}

/** Exact decimal string with trailing zeros removed. */
export function formatExact(value: bigint, decimals: number): string {
  return formatUnits(value, decimals);
}

/** Display string limited to `maxFractionDigits`, never rounding up past the true value. */
export function formatAmount(value: bigint, decimals: number, maxFractionDigits = 6): string {
  const exact = formatUnits(value, decimals);
  const [whole = "0", fraction = ""] = exact.split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const trimmed = fraction.slice(0, maxFractionDigits).replace(/0+$/, "");
  if (!trimmed) {
    if (value !== 0n && whole === "0") return `<0.${"0".repeat(Math.max(0, maxFractionDigits - 1))}1`;
    return grouped;
  }
  return `${grouped}.${trimmed}`;
}

export function shortAddress(address: Address | string, size = 4): string {
  return address.length > 2 + size * 2 ? `${address.slice(0, 2 + size)}…${address.slice(-size)}` : address;
}

export function formatGwei(value: bigint): string {
  return formatAmount(value, 9, 4);
}

export function formatTimestamp(ms: number): string {
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(ms));
}
