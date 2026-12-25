import { type Address, getAddress, isAddress } from "viem";

export type ScanResult =
  | { type: "address"; address: Address }
  | { type: "payment"; address: Address; chainId?: number; valueWei?: bigint; token?: Address; tokenAmount?: bigint }
  | { type: "walletconnect"; uri: string }
  | { type: "unknown"; reason: string };

function parseNumber(text: string | null): bigint | undefined {
  if (!text) return undefined;
  // EIP-681 allows scientific notation such as 1.5e18.
  const match = /^(\d+)(?:\.(\d+))?(?:e(\d+))?$/i.exec(text);
  if (!match) return undefined;
  const [, whole = "0", fraction = "", exponentText = "0"] = match;
  const exponent = Number(exponentText);
  if (fraction.length > exponent || exponent > 77) return undefined;
  return BigInt(whole + fraction + "0".repeat(exponent - fraction.length));
}

function strictAddress(text: string): Address | null {
  // Mixed-case addresses must carry a valid EIP-55 checksum; all-lowercase ones have none to check.
  if (!isAddress(text, { strict: text !== text.toLowerCase() })) return null;
  return getAddress(text);
}

/** Interprets scanned or pasted text: a plain address, an EIP-681 payment link, or a WalletConnect URI. */
export function parseScanned(input: string): ScanResult {
  const text = input.trim();
  if (!text) return { type: "unknown", reason: "The code is empty." };

  if (/^wc:[0-9a-f]+@2\?/i.test(text) && /symKey=/.test(text)) return { type: "walletconnect", uri: text };
  if (/^wc:/i.test(text)) return { type: "unknown", reason: "This WalletConnect code is expired or uses an unsupported version. Ask the app for a new one." };

  if (/^0x[0-9a-fA-F]{40}$/.test(text)) {
    const address = strictAddress(text);
    return address ? { type: "address", address } : { type: "unknown", reason: "This address has an invalid checksum — it may have been mistyped." };
  }

  if (/^ethereum:/i.test(text)) {
    const match = /^ethereum:(?:pay-)?(0x[0-9a-fA-F]{40})(?:@(\d+))?(?:\/([a-zA-Z_]\w*))?(?:\?(.*))?$/.exec(text);
    if (!match) return { type: "unknown", reason: "This payment link is not in a format the wallet understands." };
    const [, target = "", chain, fn, query = ""] = match;
    const targetAddress = strictAddress(target);
    if (!targetAddress) return { type: "unknown", reason: "The address in this payment link has an invalid checksum." };
    const params = new URLSearchParams(query);
    const chainId = chain ? Number(chain) : undefined;
    if (!fn) {
      return { type: "payment", address: targetAddress, chainId, valueWei: parseNumber(params.get("value")) };
    }
    if (fn === "transfer") {
      const recipient = strictAddress(params.get("address") ?? "");
      if (!recipient) return { type: "unknown", reason: "The token payment link has no valid recipient." };
      return { type: "payment", address: recipient, chainId, token: targetAddress, tokenAmount: parseNumber(params.get("uint256")) };
    }
    return { type: "unknown", reason: `This link asks the wallet to call “${fn}”, which is not supported from a QR code.` };
  }

  return { type: "unknown", reason: "This code is not an Ethereum address, payment link or WalletConnect code." };
}
