/**
 * Biometric unlock through a platform passkey (Touch ID, Face ID, Windows Hello,
 * Android biometrics) using the WebAuthn PRF extension. The authenticator
 * returns a device-bound secret only after user verification; that secret
 * wraps the vault key. No server takes part in the ceremony.
 */
import { type Bytes, fromBase64Url, randomBytes, toBase64Url } from "../lib/bytes";

interface PrfResults {
  enabled?: boolean;
  results?: { first?: ArrayBuffer | ArrayBufferView };
}

function prfBytes(value: ArrayBuffer | ArrayBufferView | undefined): Bytes | null {
  if (!value) return null;
  const view = value instanceof ArrayBuffer ? new Uint8Array(value) : new Uint8Array(value.buffer, value.byteOffset, value.byteLength);
  return view.length >= 32 ? new Uint8Array(view) : null;
}

export async function isPasskeyUnlockAvailable(): Promise<boolean> {
  try {
    if (typeof window === "undefined" || !window.isSecureContext || typeof PublicKeyCredential === "undefined") return false;
    if (!(await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable())) return false;
    const capabilities = (PublicKeyCredential as unknown as { getClientCapabilities?: () => Promise<Record<string, boolean>> }).getClientCapabilities;
    if (capabilities) {
      const result = await capabilities.call(PublicKeyCredential);
      if (result["extension:prf"] === false) return false;
    }
    return true;
  } catch {
    return false;
  }
}

export interface PasskeyEnrollment {
  credentialId: string;
  prfSalt: string;
  prfOutput: Bytes;
}

export async function evaluatePasskey(credentialId: string, prfSalt: string): Promise<Bytes> {
  const assertion = (await navigator.credentials.get({
    publicKey: {
      challenge: randomBytes(32),
      rpId: window.location.hostname,
      allowCredentials: [{ type: "public-key", id: fromBase64Url(credentialId) }],
      userVerification: "required",
      timeout: 60_000,
      extensions: { prf: { eval: { first: fromBase64Url(prfSalt) } } } as AuthenticationExtensionsClientInputs,
    },
  })) as PublicKeyCredential | null;
  if (!assertion) throw new Error("Biometric unlock was cancelled.");
  const extensions = assertion.getClientExtensionResults() as { prf?: PrfResults };
  const output = prfBytes(extensions.prf?.results?.first);
  if (!output) throw new Error("This device did not return a passkey secret. Unlock with your password instead.");
  return output;
}

export async function enrollPasskey(appName: string): Promise<PasskeyEnrollment> {
  const prfSalt = randomBytes(32);
  const credential = (await navigator.credentials.create({
    publicKey: {
      challenge: randomBytes(32),
      rp: { name: appName, id: window.location.hostname },
      user: { id: randomBytes(16), name: `${appName} Web3 vault`, displayName: `${appName} Web3 vault` },
      pubKeyCredParams: [
        { type: "public-key", alg: -7 },
        { type: "public-key", alg: -257 },
      ],
      authenticatorSelection: { authenticatorAttachment: "platform", userVerification: "required", residentKey: "preferred" },
      attestation: "none",
      timeout: 60_000,
      extensions: { prf: { eval: { first: prfSalt } } } as AuthenticationExtensionsClientInputs,
    },
  })) as PublicKeyCredential | null;
  if (!credential) throw new Error("Passkey setup was cancelled.");
  const extensions = credential.getClientExtensionResults() as { prf?: PrfResults };
  if (!extensions.prf?.enabled && !extensions.prf?.results?.first) {
    throw new Error("This device's passkeys cannot protect a vault key (the WebAuthn PRF extension is unavailable). Keep using your password.");
  }
  const credentialId = toBase64Url(new Uint8Array(credential.rawId));
  const saltText = toBase64Url(prfSalt);
  // Some authenticators only evaluate the PRF during an assertion, not at creation.
  const prfOutput = prfBytes(extensions.prf.results?.first) ?? (await evaluatePasskey(credentialId, saltText));
  return { credentialId, prfSalt: saltText, prfOutput };
}

