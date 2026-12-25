/**
 * Vault envelope. Everything sensitive (recovery phrase, private keys, even the
 * list of addresses) lives inside `payload`, encrypted with a random 256-bit
 * data key. The data key is wrapped separately by a password-derived key and,
 * optionally, by a key derived from a device passkey (WebAuthn PRF).
 */
import type { Address, Hex } from "viem";

import { type Bytes, fromBase64, fromUtf8, randomBytes, toBase64, utf8, wipe } from "../lib/bytes";
import { DEFAULT_KDF, type KdfParams, type Sealed, deriveKeyFromPassword, hkdfSha256, open, seal } from "./crypto";

export const VAULT_VERSION = 1;
const CTX_PAYLOAD = "agentwallet-vault-v1:payload";
const CTX_PASSWORD = "agentwallet-vault-v1:password-wrap";
const CTX_PASSKEY = "agentwallet-vault-v1:passkey-wrap";
const HKDF_INFO = "agentwallet-vault-v1:passkey-kek";

export type Keyring =
  | { id: string; type: "hd"; mnemonic: string; nextIndex: number }
  | { id: string; type: "key"; privateKey: Hex };

export interface AccountMeta {
  id: string;
  address: Address;
  name: string;
  kind: "hd" | "key" | "external";
  keyringId?: string;
  index?: number;
  /** EIP-6963 reverse-DNS id of the external wallet that owns this account. */
  rdns?: string;
}

export interface VaultPayload {
  version: number;
  keyrings: Keyring[];
  accounts: AccountMeta[];
  createdAt: number;
}

export interface PasskeyWrap extends Sealed {
  credentialId: string;
  prfSalt: string;
  hkdfSalt: string;
}

export interface VaultRecord {
  version: number;
  payload: Sealed;
  password: Sealed & { kdf: KdfParams; salt: string };
  passkey?: PasskeyWrap;
  updatedAt: number;
}

export interface Unlocked {
  dataKey: Bytes;
  payload: VaultPayload;
}

async function sealPayload(dataKey: Uint8Array, payload: VaultPayload): Promise<Sealed> {
  const plaintext = utf8(JSON.stringify(payload));
  try {
    return await seal(dataKey, plaintext, CTX_PAYLOAD);
  } finally {
    wipe(plaintext);
  }
}

async function openPayload(dataKey: Uint8Array, sealed: Sealed): Promise<VaultPayload> {
  const plaintext = await open(dataKey, sealed, CTX_PAYLOAD);
  try {
    const payload = JSON.parse(fromUtf8(plaintext)) as VaultPayload;
    if (payload.version !== VAULT_VERSION || !Array.isArray(payload.keyrings) || !Array.isArray(payload.accounts)) {
      throw new Error("Unsupported vault format.");
    }
    return payload;
  } finally {
    wipe(plaintext);
  }
}

async function wrapWithPassword(dataKey: Uint8Array, password: string, kdf: KdfParams): Promise<VaultRecord["password"]> {
  const salt = randomBytes(32);
  const kek = await deriveKeyFromPassword(password, salt, kdf);
  try {
    return { ...(await seal(kek, dataKey, CTX_PASSWORD)), kdf, salt: toBase64(salt) };
  } finally {
    wipe(kek);
  }
}

export async function createRecord(payload: VaultPayload, password: string, kdf: KdfParams = DEFAULT_KDF): Promise<{ record: VaultRecord; dataKey: Bytes }> {
  const dataKey = randomBytes(32);
  const record: VaultRecord = {
    version: VAULT_VERSION,
    payload: await sealPayload(dataKey, payload),
    password: await wrapWithPassword(dataKey, password, kdf),
    updatedAt: Date.now(),
  };
  return { record, dataKey };
}

export async function unlockWithPassword(record: VaultRecord, password: string): Promise<Unlocked> {
  if (record.version !== VAULT_VERSION) throw new Error("This vault was created by a newer version of the wallet.");
  const kek = await deriveKeyFromPassword(password, fromBase64(record.password.salt), record.password.kdf);
  try {
    const dataKey = await open(kek, record.password, CTX_PASSWORD);
    return { dataKey, payload: await openPayload(dataKey, record.payload) };
  } finally {
    wipe(kek);
  }
}

export async function unlockWithPasskeySecret(record: VaultRecord, prfOutput: Uint8Array): Promise<Unlocked> {
  if (!record.passkey) throw new Error("Biometric unlock is not set up for this wallet.");
  const kek = await hkdfSha256(prfOutput, fromBase64(record.passkey.hkdfSalt), HKDF_INFO);
  try {
    const dataKey = await open(kek, record.passkey, CTX_PASSKEY);
    return { dataKey, payload: await openPayload(dataKey, record.payload) };
  } finally {
    wipe(kek);
  }
}

export async function updatePayload(record: VaultRecord, dataKey: Uint8Array, payload: VaultPayload): Promise<VaultRecord> {
  return { ...record, payload: await sealPayload(dataKey, payload), updatedAt: Date.now() };
}

export async function changePassword(record: VaultRecord, dataKey: Uint8Array, nextPassword: string, kdf: KdfParams = DEFAULT_KDF): Promise<VaultRecord> {
  return { ...record, password: await wrapWithPassword(dataKey, nextPassword, kdf), updatedAt: Date.now() };
}

export async function attachPasskey(
  record: VaultRecord,
  dataKey: Uint8Array,
  passkey: { credentialId: string; prfSalt: string; prfOutput: Uint8Array },
): Promise<VaultRecord> {
  const hkdfSalt = randomBytes(32);
  const kek = await hkdfSha256(passkey.prfOutput, hkdfSalt, HKDF_INFO);
  try {
    const sealed = await seal(kek, dataKey, CTX_PASSKEY);
    return {
      ...record,
      passkey: { ...sealed, credentialId: passkey.credentialId, prfSalt: passkey.prfSalt, hkdfSalt: toBase64(hkdfSalt) },
      updatedAt: Date.now(),
    };
  } finally {
    wipe(kek);
  }
}

export function detachPasskey(record: VaultRecord): VaultRecord {
  const { passkey: _removed, ...rest } = record;
  return { ...rest, updatedAt: Date.now() };
}
