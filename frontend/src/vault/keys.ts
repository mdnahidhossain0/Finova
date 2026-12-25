import { type Address, type Hex, isHex } from "viem";
import { english, generateMnemonic, mnemonicToAccount, privateKeyToAccount, type HDAccount, type LocalAccount } from "viem/accounts";
import { validateMnemonic } from "@scure/bip39";

export type MnemonicLength = 12 | 24;

/** BIP-39 phrase from the browser CSPRNG: 128 bits for 12 words, 256 bits for 24. */
export function createMnemonic(words: MnemonicLength): string {
  return generateMnemonic(english, words === 24 ? 256 : 128);
}

export function normalizeMnemonic(input: string): string {
  return input.normalize("NFKD").trim().toLowerCase().split(/\s+/).filter(Boolean).join(" ");
}

export function parseMnemonic(input: string): string {
  const phrase = normalizeMnemonic(input);
  const count = phrase ? phrase.split(" ").length : 0;
  if (![12, 15, 18, 21, 24].includes(count)) {
    throw new Error(`A recovery phrase has 12 or 24 words. This one has ${count}.`);
  }
  const unknown = phrase.split(" ").filter((word) => !english.includes(word));
  if (unknown.length > 0) {
    throw new Error(`${unknown.length === 1 ? "This word is" : "These words are"} not in the BIP-39 word list: ${unknown.slice(0, 3).join(", ")}.`);
  }
  if (!validateMnemonic(phrase, english)) {
    throw new Error("The recovery phrase checksum is invalid. Check the word order and spelling.");
  }
  return phrase;
}

/** MetaMask-compatible path: m/44'/60'/0'/0/{index}. */
export function deriveAccount(mnemonic: string, index: number): HDAccount {
  if (!Number.isInteger(index) || index < 0 || index > 2 ** 31 - 1) throw new Error("Invalid account index.");
  return mnemonicToAccount(mnemonic, { addressIndex: index });
}

export function parsePrivateKey(input: string): Hex {
  const trimmed = input.trim();
  const candidate = (trimmed.startsWith("0x") || trimmed.startsWith("0X") ? `0x${trimmed.slice(2)}` : `0x${trimmed}`).toLowerCase();
  if (!isHex(candidate) || candidate.length !== 66) {
    throw new Error("A private key is 64 hexadecimal characters.");
  }
  try {
    privateKeyToAccount(candidate);
  } catch {
    throw new Error("This private key is not valid for the secp256k1 curve.");
  }
  return candidate;
}

export function accountFromPrivateKey(privateKey: Hex): LocalAccount {
  return privateKeyToAccount(privateKey);
}

export function addressOf(account: LocalAccount): Address {
  return account.address;
}
