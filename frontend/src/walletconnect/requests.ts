import { type Address, type Hex, getAddress, hexToBigInt, hexToString, isAddress, isHex } from "viem";

export const SUPPORTED_METHODS = ["eth_sendTransaction", "personal_sign", "eth_signTypedData_v4", "eth_signTypedData", "wallet_switchEthereumChain"];
export const SUPPORTED_EVENTS = ["accountsChanged", "chainChanged"];

export const RPC_ERRORS = {
  userRejected: { code: 4001, message: "User rejected the request." },
  unauthorized: { code: 4100, message: "The requested account is not authorised for this session." },
  unsupportedMethod: { code: 4200, message: "The wallet does not support this method." },
  unsupportedChain: { code: 4902, message: "The wallet does not support this chain." },
  invalidParams: { code: -32602, message: "Invalid request parameters." },
  internal: { code: -32603, message: "The wallet could not complete the request." },
} as const;

export interface TypedDataPayload {
  domain: Record<string, unknown>;
  types: Record<string, Array<{ name: string; type: string }>>;
  primaryType: string;
  message: Record<string, unknown>;
}

export type ParsedRequest =
  | { kind: "send-transaction"; chainId: number; from: Address; to?: Address; value: bigint; data?: Hex; gas?: bigint }
  | { kind: "personal-sign"; chainId: number; address: Address; messageHex: Hex; messageText: string | null }
  | { kind: "typed-data"; chainId: number; address: Address; typedData: TypedDataPayload; grantsSpending: boolean }
  | { kind: "switch-chain"; chainId: number }
  | { kind: "invalid"; error: { code: number; message: string } };

export function parseCaipChain(caip: string): number | null {
  const match = /^eip155:(\d+)$/.exec(caip);
  return match ? Number(match[1]) : null;
}

function invalid(message: string, base: { code: number } = RPC_ERRORS.invalidParams): ParsedRequest {
  return { kind: "invalid", error: { code: base.code, message } };
}

function asAddress(value: unknown): Address | null {
  return typeof value === "string" && isAddress(value, { strict: false }) ? getAddress(value) : null;
}

function quantity(value: unknown): bigint | undefined | null {
  if (value === undefined || value === null || value === "") return undefined;
  if (typeof value === "string" && isHex(value) && value.length <= 66) return hexToBigInt(value);
  return null;
}

/** Shows signed text only when it is clean printable UTF-8; otherwise the user sees the raw hex. */
function readableText(hex: Hex): string | null {
  try {
    const text = hexToString(hex);
    return /^[\P{C}\n\r\t]*$/u.test(text) && !text.includes("�") ? text : null;
  } catch {
    return null;
  }
}

// EIP-2612 / Permit2 style messages approve token spending without an on-chain transaction.
const SPENDING_PRIMARY_TYPES = /^(permit|permitsingle|permitbatch|permittransferfrom|permitbatchtransferfrom|permitwitnesstransferfrom|orderComponents|order)$/i;

export function parseRequest(caipChain: string, method: string, params: unknown, allowedAddresses: Address[]): ParsedRequest {
  const chainId = parseCaipChain(caipChain);
  if (chainId === null) return invalid("Only EVM chains are supported.", RPC_ERRORS.unsupportedChain);
  const list = Array.isArray(params) ? params : [];
  const authorised = (address: Address) => allowedAddresses.includes(address);

  if (method === "eth_sendTransaction") {
    const tx = list[0] as Record<string, unknown> | undefined;
    if (!tx || typeof tx !== "object") return invalid("Missing transaction.");
    const from = asAddress(tx.from);
    if (!from) return invalid("Transaction has no valid sender.");
    if (!authorised(from)) return invalid(RPC_ERRORS.unauthorized.message, RPC_ERRORS.unauthorized);
    const to = tx.to === undefined || tx.to === null || tx.to === "" ? undefined : asAddress(tx.to);
    if (to === null) return invalid("Transaction recipient is not a valid address.");
    const value = quantity(tx.value);
    const gas = quantity(tx.gas ?? tx.gasLimit);
    if (value === null || gas === null) return invalid("Transaction amounts must be hex quantities.");
    const data = tx.data ?? tx.input;
    if (data !== undefined && data !== null && !(typeof data === "string" && isHex(data))) return invalid("Transaction data must be hex.");
    if (!to && (!data || data === "0x")) return invalid("Transaction has no recipient and no data.");
    return { kind: "send-transaction", chainId, from, to, value: value ?? 0n, data: (data as Hex | undefined) ?? undefined, gas: gas ?? undefined };
  }

  if (method === "personal_sign") {
    // Spec order is [message, address]; some apps send [address, message].
    const first = list[0];
    const second = list[1];
    const address = asAddress(second) ?? asAddress(first);
    const message = asAddress(second) ? first : second;
    if (!address || typeof message !== "string") return invalid("personal_sign needs a message and an address.");
    if (!authorised(address)) return invalid(RPC_ERRORS.unauthorized.message, RPC_ERRORS.unauthorized);
    const messageHex: Hex = isHex(message) ? message : (`0x${Array.from(new TextEncoder().encode(message), (b) => b.toString(16).padStart(2, "0")).join("")}` as Hex);
    return { kind: "personal-sign", chainId, address, messageHex, messageText: readableText(messageHex) };
  }

  if (method === "eth_signTypedData_v4" || method === "eth_signTypedData") {
    const address = asAddress(list[0]);
    if (!address) return invalid("Typed data request has no valid address.");
    if (!authorised(address)) return invalid(RPC_ERRORS.unauthorized.message, RPC_ERRORS.unauthorized);
    let typedData: TypedDataPayload;
    try {
      typedData = (typeof list[1] === "string" ? JSON.parse(list[1]) : list[1]) as TypedDataPayload;
    } catch {
      return invalid("Typed data is not valid JSON.");
    }
    if (!typedData || typeof typedData !== "object" || typeof typedData.primaryType !== "string" || typeof typedData.types !== "object" || !typedData.types || typeof typedData.message !== "object" || !typedData.message) {
      return invalid("Typed data is missing its types, primaryType or message.");
    }
    const domain = (typedData.domain ?? {}) as Record<string, unknown>;
    if (domain.chainId !== undefined && Number(domain.chainId) !== chainId) {
      return invalid(`This message is for chain ${String(domain.chainId)}, but the request came on chain ${chainId}.`);
    }
    const { EIP712Domain: _domainType, ...types } = typedData.types;
    return {
      kind: "typed-data",
      chainId,
      address,
      typedData: { domain, types, primaryType: typedData.primaryType, message: typedData.message },
      grantsSpending: SPENDING_PRIMARY_TYPES.test(typedData.primaryType),
    };
  }

  if (method === "wallet_switchEthereumChain") {
    const target = quantity((list[0] as { chainId?: unknown } | undefined)?.chainId);
    if (target === null || target === undefined) return invalid("Missing chain id.");
    return { kind: "switch-chain", chainId: Number(target) };
  }

  return invalid(
    method === "eth_sign" ? "eth_sign is disabled because it can sign arbitrary transactions without showing what they do." : RPC_ERRORS.unsupportedMethod.message,
    RPC_ERRORS.unsupportedMethod,
  );
}
