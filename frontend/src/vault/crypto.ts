import { scryptAsync } from "@noble/hashes/scrypt.js";

import { type Bytes, fromBase64, randomBytes, toBase64, utf8 } from "../lib/bytes";

export interface KdfParams {
  name: "scrypt";
  N: number;
  r: number;
  p: number;
}

/** OWASP-recommended scrypt cost (2^17, r=8, p=1): about 128 MB per guess. */
export const DEFAULT_KDF: KdfParams = { name: "scrypt", N: 2 ** 17, r: 8, p: 1 };

export interface Sealed {
  iv: string;
  data: string;
}

export class DecryptionError extends Error {
  constructor(message = "Could not decrypt: the key is wrong or the data was modified.") {
    super(message);
    this.name = "DecryptionError";
  }
}

export async function deriveKeyFromPassword(
  password: string,
  salt: Uint8Array,
  params: KdfParams,
  onProgress?: (fraction: number) => void,
): Promise<Bytes> {
  if (params.name !== "scrypt") throw new Error("Unsupported key-derivation function.");
  const key = await scryptAsync(utf8(password.normalize("NFKC")), salt, {
    N: params.N,
    r: params.r,
    p: params.p,
    dkLen: 32,
    onProgress,
  });
  return new Uint8Array(key);
}

async function importAesKey(keyBytes: Uint8Array, usage: KeyUsage): Promise<CryptoKey> {
  if (keyBytes.length !== 32) throw new Error("AES-256 keys must be 32 bytes.");
  return crypto.subtle.importKey("raw", keyBytes as BufferSource, "AES-GCM", false, [usage]);
}

export async function seal(keyBytes: Uint8Array, plaintext: Uint8Array, context: string): Promise<Sealed> {
  const iv = randomBytes(12);
  const key = await importAesKey(keyBytes, "encrypt");
  const data = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv, additionalData: utf8(context) },
    key,
    plaintext as BufferSource,
  );
  return { iv: toBase64(iv), data: toBase64(new Uint8Array(data)) };
}

export async function open(keyBytes: Uint8Array, sealed: Sealed, context: string): Promise<Bytes> {
  const key = await importAesKey(keyBytes, "decrypt");
  try {
    const data = await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: fromBase64(sealed.iv), additionalData: utf8(context) },
      key,
      fromBase64(sealed.data),
    );
    return new Uint8Array(data);
  } catch {
    throw new DecryptionError();
  }
}

export async function hkdfSha256(secret: Uint8Array, salt: Uint8Array, info: string): Promise<Bytes> {
  const key = await crypto.subtle.importKey("raw", secret as BufferSource, "HKDF", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits(
    { name: "HKDF", hash: "SHA-256", salt: salt as BufferSource, info: utf8(info) },
    key,
    256,
  );
  return new Uint8Array(bits);
}
