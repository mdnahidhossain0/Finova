import { describe, expect, it } from "vitest";
import { getAddress, stringToHex } from "viem";

import { RPC_ERRORS, parseCaipChain, parseRequest } from "./requests";

const ALICE = getAddress("0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266");
const BOB = getAddress("0x70997970C51812dc3A010C7d01b50e0d17dc79C8");
const allowed = [ALICE];

describe("WalletConnect request parsing", () => {
  it("parses chain identifiers", () => {
    expect(parseCaipChain("eip155:137")).toBe(137);
    expect(parseCaipChain("solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp")).toBeNull();
    expect(parseRequest("solana:x", "personal_sign", [], allowed)).toMatchObject({ kind: "invalid", error: { code: 4902 } });
  });

  it("parses eth_sendTransaction and only for authorised senders", () => {
    const parsed = parseRequest("eip155:1", "eth_sendTransaction", [{ from: ALICE.toLowerCase(), to: BOB, value: "0xde0b6b3a7640000", data: "0x", gas: "0x5208" }], allowed);
    expect(parsed).toEqual({ kind: "send-transaction", chainId: 1, from: ALICE, to: BOB, value: 10n ** 18n, data: "0x", gas: 21000n });

    expect(parseRequest("eip155:1", "eth_sendTransaction", [{ from: BOB, to: ALICE }], allowed)).toMatchObject({ kind: "invalid", error: { code: RPC_ERRORS.unauthorized.code } });
    expect(parseRequest("eip155:1", "eth_sendTransaction", [{ from: ALICE, to: "0x123" }], allowed).kind).toBe("invalid");
    expect(parseRequest("eip155:1", "eth_sendTransaction", [{ from: ALICE, to: BOB, value: "12" }], allowed).kind).toBe("invalid");
    expect(parseRequest("eip155:1", "eth_sendTransaction", [{ from: ALICE }], allowed).kind).toBe("invalid");
    expect(parseRequest("eip155:1", "eth_sendTransaction", [], allowed).kind).toBe("invalid");
    expect(parseRequest("eip155:1", "eth_sendTransaction", [{ from: ALICE, data: "0x6080" }], allowed)).toMatchObject({ kind: "send-transaction", to: undefined, value: 0n });
  });

  it("parses personal_sign in either parameter order and exposes readable text only", () => {
    const hex = stringToHex("Sign in to Example\nNonce: 42");
    expect(parseRequest("eip155:1", "personal_sign", [hex, ALICE], allowed)).toEqual({ kind: "personal-sign", chainId: 1, address: ALICE, messageHex: hex, messageText: "Sign in to Example\nNonce: 42" });
    expect(parseRequest("eip155:1", "personal_sign", [ALICE, hex], allowed)).toMatchObject({ kind: "personal-sign", messageHex: hex });
    expect(parseRequest("eip155:1", "personal_sign", ["0xdeadbeefff", ALICE], allowed)).toMatchObject({ messageText: null });
    expect(parseRequest("eip155:1", "personal_sign", [stringToHex("safe‮text"), ALICE], allowed)).toMatchObject({ messageText: null });
    expect(parseRequest("eip155:1", "personal_sign", [hex, BOB], allowed)).toMatchObject({ kind: "invalid", error: { code: 4100 } });
  });

  it("parses typed data, strips EIP712Domain and flags spending permits", () => {
    const typed = {
      domain: { name: "USD Coin", version: "2", chainId: 1, verifyingContract: BOB },
      primaryType: "Permit",
      types: {
        EIP712Domain: [{ name: "name", type: "string" }],
        Permit: [{ name: "owner", type: "address" }, { name: "spender", type: "address" }, { name: "value", type: "uint256" }],
      },
      message: { owner: ALICE, spender: BOB, value: "1000" },
    };
    const parsed = parseRequest("eip155:1", "eth_signTypedData_v4", [ALICE, JSON.stringify(typed)], allowed);
    if (parsed.kind !== "typed-data") throw new Error("expected typed data");
    expect(parsed.grantsSpending).toBe(true);
    expect(Object.keys(parsed.typedData.types)).toEqual(["Permit"]);

    const login = { ...typed, primaryType: "Login", types: { Login: [{ name: "owner", type: "address" }] } };
    expect(parseRequest("eip155:1", "eth_signTypedData_v4", [ALICE, login], allowed)).toMatchObject({ kind: "typed-data", grantsSpending: false });
    expect(parseRequest("eip155:137", "eth_signTypedData_v4", [ALICE, JSON.stringify(typed)], allowed)).toMatchObject({ kind: "invalid" });
    expect(parseRequest("eip155:1", "eth_signTypedData_v4", [ALICE, "{not json"], allowed).kind).toBe("invalid");
    expect(parseRequest("eip155:1", "eth_signTypedData_v4", [ALICE, { primaryType: "X" }], allowed).kind).toBe("invalid");
  });

  it("handles chain switching and refuses blind or unknown methods", () => {
    expect(parseRequest("eip155:1", "wallet_switchEthereumChain", [{ chainId: "0x89" }], allowed)).toEqual({ kind: "switch-chain", chainId: 137 });
    expect(parseRequest("eip155:1", "eth_sign", [ALICE, "0x" + "00".repeat(32)], allowed)).toMatchObject({ kind: "invalid", error: { code: 4200 } });
    expect(parseRequest("eip155:1", "eth_signTransaction", [{}], allowed)).toMatchObject({ kind: "invalid", error: { code: 4200 } });
  });
});
