import { describe, expect, it } from "vitest";
import { encodeFunctionData, erc20Abi, getAddress, maxUint256, parseAbi, parseGwei } from "viem";

import { CURATED_TOKENS, looksLikeSpam, sanitizeTokenText } from "./assets/tokens";
import { bumpFee, computeEip1559Tiers, computeLegacyTiers } from "./chains/fees";
import { formatAmount, parseAmount, shortAddress } from "./lib/format";
import { parseScanned } from "./scan/parse";
import { decodeCall, grantsSpendingPower } from "./tx/decode";
import { type AlchemyTransfer, normalizeTransfers } from "./tx/history";
import { erc20TransferData } from "./tx/prepare";

const ALICE = getAddress("0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266");
const BOB = getAddress("0x70997970C51812dc3A010C7d01b50e0d17dc79C8");
const USDC = getAddress("0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48");

describe("amounts", () => {
  it("parses decimals exactly and rejects ambiguous input", () => {
    expect(parseAmount("1.5", 18)).toBe(1_500_000_000_000_000_000n);
    expect(parseAmount("0.000001", 6)).toBe(1n);
    expect(parseAmount("1,000.25", 6)).toBe(1_000_250_000n);
    expect(() => parseAmount("0.0000001", 6)).toThrow(/at most 6 decimal/);
    for (const bad of ["", ".", "-1", "1e18", "1.2.3", "abc", "0", "0.0"]) expect(() => parseAmount(bad, 18)).toThrow();
  });

  it("formats without rounding up or hiding dust", () => {
    expect(formatAmount(1_999_999_999_999_999_999n, 18, 4)).toBe("1.9999");
    expect(formatAmount(1_234_567_000_000n, 6)).toBe("1,234,567");
    expect(formatAmount(1n, 18, 6)).toBe("<0.000001");
    expect(formatAmount(0n, 18)).toBe("0");
    expect(shortAddress(ALICE)).toBe("0xf39F…2266");
  });
});

describe("fees", () => {
  it("builds ordered EIP-1559 tiers from fee history", () => {
    const base = [parseGwei("20"), parseGwei("21"), parseGwei("22")];
    const rewards = [
      [parseGwei("1"), parseGwei("2"), parseGwei("5")],
      [parseGwei("1.2"), parseGwei("2.5"), parseGwei("4")],
    ];
    const { tiers, baseFee } = computeEip1559Tiers(base, rewards);
    expect(baseFee).toBe(parseGwei("22"));
    const { slow, normal, fast } = tiers;
    if (slow.type !== "eip1559" || normal.type !== "eip1559" || fast.type !== "eip1559") throw new Error("expected eip1559");
    expect(slow.maxPriorityFeePerGas).toBe(parseGwei("1.2"));
    expect(normal.maxPriorityFeePerGas).toBe(parseGwei("2.5"));
    expect(fast.maxPriorityFeePerGas).toBe(parseGwei("5"));
    expect(slow.maxFeePerGas).toBe(parseGwei("27.5") + parseGwei("1.2"));
    expect(fast.maxFeePerGas).toBe(parseGwei("44") + parseGwei("5"));
    expect(normal.expectedGasPrice).toBe(parseGwei("24.5"));
    // The cap always covers the next block's base fee plus the tip.
    for (const tier of [slow, normal, fast]) expect(tier.maxFeePerGas).toBeGreaterThanOrEqual(parseGwei("22") + tier.maxPriorityFeePerGas);
  });

  it("stays valid when the network reports no tips", () => {
    const { tiers } = computeEip1559Tiers([10n, 10n], [[0n, 0n, 0n]]);
    expect(tiers.slow.type === "eip1559" && tiers.slow.maxPriorityFeePerGas).toBe(1n);
    expect(() => computeEip1559Tiers([], [])).toThrow(/no fee history/);
  });

  it("builds legacy tiers and replacement fees above the node minimum", () => {
    const { tiers } = computeLegacyTiers(parseGwei("3"));
    expect(tiers.slow).toMatchObject({ type: "legacy", gasPrice: parseGwei("3") });
    expect(tiers.fast).toMatchObject({ gasPrice: parseGwei("3.9") });
    expect(() => computeLegacyTiers(0n)).toThrow();

    const previous = { type: "eip1559" as const, maxFeePerGas: 100n, maxPriorityFeePerGas: 10n, expectedGasPrice: 60n };
    const market = { type: "eip1559" as const, maxFeePerGas: 90n, maxPriorityFeePerGas: 50n, expectedGasPrice: 80n };
    const bumped = bumpFee(previous, market);
    if (bumped.type !== "eip1559") throw new Error("expected eip1559");
    expect(bumped.maxFeePerGas * 1000n).toBeGreaterThanOrEqual(previous.maxFeePerGas * 1125n);
    expect(bumped.maxPriorityFeePerGas).toBe(50n);
    expect(() => bumpFee(previous, tiers.slow)).toThrow(/Fee type changed/);
  });
});

describe("token list", () => {
  it("contains only checksummed, unique addresses with sane decimals", () => {
    const seen = new Set<string>();
    for (const token of CURATED_TOKENS) {
      expect(getAddress(token.address)).toBe(token.address);
      expect(token.decimals === 6 || token.decimals === 18).toBe(true);
      const key = `${token.chainId}:${token.address}`;
      expect(seen.has(key)).toBe(false);
      seen.add(key);
    }
    expect(new Set(CURATED_TOKENS.map((token) => token.chainId))).toEqual(new Set([1, 10, 56, 137, 8453, 42161, 11155111]));
  });

  it("strips control characters and flags phishing-style token names", () => {
    expect(sanitizeTokenText("US‮DC\u0000 ", 12)).toBe("USDC");
    expect(looksLikeSpam("USDC", "Visit claim-usdc.com to claim")).toBe(true);
    expect(looksLikeSpam("$ 1000", "Reward")).toBe(true);
    expect(looksLikeSpam("USDC", "USD Coin")).toBe(false);
  });
});

describe("transaction decoding", () => {
  it("explains transfers, approvals and unknown calls", () => {
    expect(decodeCall(BOB, undefined)).toEqual({ kind: "native-transfer" });
    expect(decodeCall(null, "0x6080")).toEqual({ kind: "contract-deploy" });
    expect(decodeCall(USDC, erc20TransferData(BOB, 5_000_000n))).toEqual({ kind: "erc20-transfer", token: USDC, to: BOB, amount: 5_000_000n });

    const unlimited = decodeCall(USDC, encodeFunctionData({ abi: erc20Abi, functionName: "approve", args: [BOB, maxUint256] }));
    expect(unlimited).toMatchObject({ kind: "erc20-approve", spender: BOB, unlimited: true });
    expect(grantsSpendingPower(unlimited)).toBe(true);

    const revoke = decodeCall(USDC, encodeFunctionData({ abi: erc20Abi, functionName: "approve", args: [BOB, 0n] }));
    expect(revoke).toMatchObject({ kind: "erc20-approve", unlimited: false });
    expect(grantsSpendingPower(revoke)).toBe(false);

    const approveAll = decodeCall(USDC, encodeFunctionData({ abi: parseAbi(["function setApprovalForAll(address operator, bool approved)"]), functionName: "setApprovalForAll", args: [BOB, true] }));
    expect(approveAll).toEqual({ kind: "approve-all", collection: USDC, operator: BOB, approved: true });
    expect(grantsSpendingPower(approveAll)).toBe(true);

    expect(decodeCall(USDC, "0xdeadbeef00")).toEqual({ kind: "contract-call", to: USDC, selector: "0xdeadbeef" });
    expect(grantsSpendingPower(decodeCall(BOB, "0x"))).toBe(false);
  });
});

describe("scanned codes", () => {
  it("recognises addresses and rejects bad checksums", () => {
    expect(parseScanned(` ${ALICE} `)).toEqual({ type: "address", address: ALICE });
    expect(parseScanned(ALICE.toLowerCase())).toEqual({ type: "address", address: ALICE });
    expect(parseScanned(ALICE.replace("f39F", "F39f")).type).toBe("unknown");
    expect(parseScanned("hello").type).toBe("unknown");
    expect(parseScanned("").type).toBe("unknown");
  });

  it("parses EIP-681 native and token payment links", () => {
    expect(parseScanned(`ethereum:${ALICE}@137?value=1.5e18`)).toEqual({ type: "payment", address: ALICE, chainId: 137, valueWei: 1_500_000_000_000_000_000n });
    expect(parseScanned(`ethereum:${ALICE}`)).toEqual({ type: "payment", address: ALICE, chainId: undefined, valueWei: undefined });
    expect(parseScanned(`ethereum:${USDC}@1/transfer?address=${BOB}&uint256=2500000`)).toEqual({ type: "payment", address: BOB, chainId: 1, token: USDC, tokenAmount: 2_500_000n });
    expect(parseScanned(`ethereum:${USDC}/approve?address=${BOB}&uint256=1`).type).toBe("unknown");
    expect(parseScanned(`ethereum:${USDC}/transfer?uint256=1`).type).toBe("unknown");
  });

  it("recognises WalletConnect v2 codes only", () => {
    const uri = "wc:7f6e504bfad60b485450578e05678ed3e8e8c4751d3c6160be17160d63ec90f9@2?relay-protocol=irn&symKey=587d5484ce2a2a6ee3ba1962fdd7e8588e06200c46823bd18fbd67def96ad303";
    expect(parseScanned(uri)).toEqual({ type: "walletconnect", uri });
    expect(parseScanned("wc:8a5e5bdc-a0e4-4702-ba63-8f1a5655744f@1?bridge=https%3A%2F%2Fbridge.walletconnect.org&key=41791102999c339c844880b23950704cc43aa840f3739e365323cda4dfa89e7a").type).toBe("unknown");
  });
});

describe("history", () => {
  const transfer = (overrides: Partial<AlchemyTransfer>): AlchemyTransfer => ({
    category: "external", blockNum: "0x10", from: ALICE.toLowerCase(), to: BOB.toLowerCase(), value: 1, asset: "ETH",
    uniqueId: "a:external", hash: "0x" + "ab".repeat(32), rawContract: { value: "0xde0b6b3a7640000", address: null, decimal: "0x12" },
    metadata: { blockTimestamp: "2026-01-02T03:04:05.000Z" }, ...overrides,
  });

  it("normalises direction, amounts and ordering, and de-duplicates", () => {
    const entries = normalizeTransfers(
      [
        transfer({}),
        transfer({}),
        transfer({ uniqueId: "b:log:1", blockNum: "0x20", category: "erc20", from: BOB, to: ALICE, asset: "USDC", rawContract: { value: "0x4c4b40", address: USDC.toLowerCase(), decimal: "0x6" } }),
        transfer({ uniqueId: "c:nft", category: "erc721" }),
      ],
      ALICE, 1, "ETH", new Set([`1:${USDC.toLowerCase()}`]),
    );
    expect(entries.map((entry) => entry.id)).toEqual(["b:log:1", "a:external"]);
    expect(entries[0]).toMatchObject({ direction: "in", asset: "USDC", amount: "5", tokenAddress: USDC, unverifiedToken: false, zeroValue: false });
    expect(entries[1]).toMatchObject({ direction: "out", asset: "ETH", amount: "1", from: ALICE, to: BOB, timestamp: Date.parse("2026-01-02T03:04:05.000Z") });
  });

  it("flags address-poisoning patterns: zero-value transfers and look-alike tokens", () => {
    const [entry] = normalizeTransfers(
      [transfer({ uniqueId: "z", category: "erc20", from: BOB, to: ALICE, asset: "USDC‮", value: 0, rawContract: { value: "0x0", address: "0x000000000000000000000000000000000000dEaD", decimal: "0x6" } })],
      ALICE, 1, "ETH", new Set([`1:${USDC.toLowerCase()}`]),
    );
    expect(entry).toMatchObject({ zeroValue: true, unverifiedToken: true, asset: "USDC" });
  });
});
