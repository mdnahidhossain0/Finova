import "fake-indexeddb/auto";

import { describe, expect, it } from "vitest";

import { WalletDb } from "../lib/db";
import { toBase64, fromBase64, randomBytes } from "../lib/bytes";
import type { KdfParams } from "./crypto";
import { DecryptionError, DEFAULT_KDF, hkdfSha256, open, seal } from "./crypto";
import { createMnemonic, deriveAccount, parseMnemonic, parsePrivateKey } from "./keys";
import { VaultManager, VaultLockedError, WrongPasswordError } from "./manager";
import { assessPassword } from "./password";
import type { VaultRecord } from "./record";

// Cheap parameters keep the suite fast; one test below exercises the production cost.
const FAST_KDF: KdfParams = { name: "scrypt", N: 2 ** 10, r: 8, p: 1 };
// Widely published development mnemonics (Hardhat/Anvil and the BIP-39 reference vector).
const HARDHAT = "test test test test test test test test test test test junk";
const ABANDON = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const PASSWORD = "correct horse battery staple 42";

let counter = 0;
function freshManager(): { db: WalletDb; manager: VaultManager } {
  counter += 1;
  const db = new WalletDb(`vault-test-${counter}`);
  return { db, manager: new VaultManager(db, FAST_KDF) };
}

describe("key derivation", () => {
  it("derives MetaMask-compatible addresses from published vectors", () => {
    expect(deriveAccount(HARDHAT, 0).address).toBe("0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266");
    expect(deriveAccount(HARDHAT, 1).address).toBe("0x70997970C51812dc3A010C7d01b50e0d17dc79C8");
    expect(deriveAccount(ABANDON, 0).address).toBe("0x9858EfFD232B4033E47d90003D41EC34EcaEda94");
  });

  it("generates valid 12- and 24-word phrases with fresh entropy", () => {
    const twelve = createMnemonic(12);
    const twentyFour = createMnemonic(24);
    expect(twelve.split(" ")).toHaveLength(12);
    expect(twentyFour.split(" ")).toHaveLength(24);
    expect(parseMnemonic(twelve)).toBe(twelve);
    expect(parseMnemonic(twentyFour)).toBe(twentyFour);
    expect(createMnemonic(12)).not.toBe(twelve);
  });

  it("normalises spacing and case, and rejects bad phrases with a reason", () => {
    expect(parseMnemonic(`  ${HARDHAT.toUpperCase().replace(/ /g, "   ")} \n`)).toBe(HARDHAT);
    expect(() => parseMnemonic("test test test")).toThrow(/12 or 24 words/);
    expect(() => parseMnemonic(HARDHAT.replace("junk", "jumk"))).toThrow(/not in the BIP-39 word list: jumk/);
    expect(() => parseMnemonic(HARDHAT.replace("junk", "test"))).toThrow(/checksum/);
  });

  it("accepts private keys with or without 0x and rejects invalid ones", () => {
    const key = "ac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80";
    expect(parsePrivateKey(key)).toBe(`0x${key}`);
    expect(parsePrivateKey(` 0x${key.toUpperCase()} `)).toBe(`0x${key}`);
    expect(() => parsePrivateKey("0x1234")).toThrow(/64 hexadecimal/);
    expect(() => parsePrivateKey("0x" + "0".repeat(64))).toThrow(/not valid/);
    expect(() => parsePrivateKey("0x" + "f".repeat(64))).toThrow(/not valid/);
  });
});

describe("authenticated encryption", () => {
  it("round-trips and rejects a wrong key, wrong context, or modified ciphertext", async () => {
    const key = randomBytes(32);
    const sealed = await seal(key, new TextEncoder().encode("secret"), "ctx");
    expect(new TextDecoder().decode(await open(key, sealed, "ctx"))).toBe("secret");
    await expect(open(randomBytes(32), sealed, "ctx")).rejects.toBeInstanceOf(DecryptionError);
    await expect(open(key, sealed, "other")).rejects.toBeInstanceOf(DecryptionError);
    const tampered = fromBase64(sealed.data);
    tampered[0] = tampered[0]! ^ 1;
    await expect(open(key, { ...sealed, data: toBase64(tampered) }, "ctx")).rejects.toBeInstanceOf(DecryptionError);
  });

  it("uses a fresh nonce for every encryption", async () => {
    const key = randomBytes(32);
    const first = await seal(key, new Uint8Array([1, 2, 3]), "ctx");
    const second = await seal(key, new Uint8Array([1, 2, 3]), "ctx");
    expect(first.iv).not.toBe(second.iv);
    expect(first.data).not.toBe(second.data);
  });

  it("derives stable, input-separated keys with HKDF", async () => {
    const secret = new Uint8Array(32).fill(7);
    const salt = new Uint8Array(32).fill(9);
    expect(toBase64(await hkdfSha256(secret, salt, "a"))).toBe(toBase64(await hkdfSha256(secret, salt, "a")));
    expect(toBase64(await hkdfSha256(secret, salt, "a"))).not.toBe(toBase64(await hkdfSha256(secret, salt, "b")));
  });
});

describe("vault", () => {
  it("stores only ciphertext and restores the same accounts after unlock", async () => {
    const { db, manager } = freshManager();
    await manager.load();
    expect(manager.exists).toBe(false);

    const account = await manager.createFromMnemonic(HARDHAT, PASSWORD);
    expect(account.address).toBe("0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266");

    const stored = JSON.stringify(await db.get<VaultRecord>("vault", "record"));
    for (const secret of ["junk", "test test", account.address, account.address.toLowerCase(), "Account 1", PASSWORD]) {
      expect(stored).not.toContain(secret);
    }

    manager.lock();
    expect(manager.isUnlocked).toBe(false);
    expect(manager.accounts()).toEqual([]);
    expect(() => manager.signer(account.id)).toThrow(VaultLockedError);

    const reopened = new VaultManager(db, FAST_KDF);
    await reopened.load();
    expect(reopened.exists).toBe(true);
    await expect(reopened.unlock("wrong password entirely")).rejects.toBeInstanceOf(WrongPasswordError);
    expect(reopened.isUnlocked).toBe(false);
    await reopened.unlock(PASSWORD);
    expect(reopened.accounts()).toEqual([account]);
    expect(reopened.signer(account.id).address).toBe(account.address);
  });

  it("derives further accounts, imports keys, and never duplicates an address", async () => {
    const { manager } = freshManager();
    await manager.load();
    await manager.createFromMnemonic(HARDHAT, PASSWORD);

    const second = await manager.addDerivedAccount();
    expect(second.address).toBe("0x70997970C51812dc3A010C7d01b50e0d17dc79C8");
    expect(second.name).toBe("Account 2");

    // Hardhat account #2's key, imported directly.
    const imported = await manager.importPrivateKey("0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a", "Trading");
    expect(imported.address).toBe("0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC");
    // Deriving the next account skips the address that is already present.
    const third = await manager.addDerivedAccount();
    expect(third.address).toBe("0x90F79bf6EB2c4f870365E785982E1f101E93b906");
    await expect(manager.importPrivateKey("0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a")).rejects.toThrow(/already in the wallet/);

    await manager.renameAccount(imported.id, "  Savings  ");
    expect(manager.accounts().find((item) => item.id === imported.id)?.name).toBe("Savings");
    await manager.removeAccount(imported.id);
    expect(manager.accounts().map((item) => item.address)).not.toContain(imported.address);
  });

  it("signs with the derived key and produces recoverable signatures", async () => {
    const { manager } = freshManager();
    await manager.load();
    const account = await manager.createFromMnemonic(HARDHAT, PASSWORD);
    const { verifyMessage, recoverTransactionAddress, parseEther } = await import("viem");

    const signature = await manager.signer(account.id).signMessage({ message: "hello" });
    expect(await verifyMessage({ address: account.address, message: "hello", signature })).toBe(true);

    const serialized = await manager.signer(account.id).signTransaction({
      chainId: 11155111, type: "eip1559", nonce: 0, to: "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
      value: parseEther("0.01"), gas: 21000n, maxFeePerGas: 30_000_000_000n, maxPriorityFeePerGas: 1_000_000_000n,
    });
    expect(serialized.startsWith("0x02")).toBe(true);
    expect(await recoverTransactionAddress({ serializedTransaction: serialized as `0x02${string}` })).toBe(account.address);
  });

  it("requires the password to reveal the phrase or export a key", async () => {
    const { manager } = freshManager();
    await manager.load();
    const account = await manager.createFromMnemonic(HARDHAT, PASSWORD);

    await expect(manager.revealMnemonic("not the password")).rejects.toBeInstanceOf(WrongPasswordError);
    await expect(manager.exportPrivateKey(account.id, "not the password")).rejects.toBeInstanceOf(WrongPasswordError);
    expect(await manager.revealMnemonic(PASSWORD)).toBe(HARDHAT);
    expect(await manager.exportPrivateKey(account.id, PASSWORD)).toBe("0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80");
  });

  it("changes the password without touching the keys", async () => {
    const { db, manager } = freshManager();
    await manager.load();
    const account = await manager.createFromMnemonic(HARDHAT, PASSWORD);
    await expect(manager.changePassword("wrong", "another long passphrase 7")).rejects.toBeInstanceOf(WrongPasswordError);
    await manager.changePassword(PASSWORD, "another long passphrase 7");

    const reopened = new VaultManager(db, FAST_KDF);
    await reopened.load();
    await expect(reopened.unlock(PASSWORD)).rejects.toBeInstanceOf(WrongPasswordError);
    await reopened.unlock("another long passphrase 7");
    expect(reopened.accounts()[0]?.address).toBe(account.address);
  });

  it("unlocks with a passkey secret and rejects a different one", async () => {
    const { db, manager } = freshManager();
    await manager.load();
    const account = await manager.createFromPrivateKey("0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80", PASSWORD);
    const deviceSecret = new Uint8Array(32).fill(42);
    await manager.enablePasskey({ credentialId: "cred", prfSalt: "salt", prfOutput: new Uint8Array(deviceSecret) });
    expect(manager.passkey).toEqual({ credentialId: "cred", prfSalt: "salt" });

    const reopened = new VaultManager(db, FAST_KDF);
    await reopened.load();
    await expect(reopened.unlockWithPasskey(new Uint8Array(32).fill(1))).rejects.toThrow(/no longer matches/);
    await reopened.unlockWithPasskey(new Uint8Array(deviceSecret));
    expect(reopened.accounts()[0]?.address).toBe(account.address);
    expect(reopened.hasRecoveryPhrase).toBe(false);

    await reopened.disablePasskey();
    expect(reopened.passkey).toBeNull();
    reopened.lock();
    await expect(reopened.unlockWithPasskey(new Uint8Array(deviceSecret))).rejects.toThrow(/not set up/);
  });

  it("deletes the vault permanently on request", async () => {
    const { db, manager } = freshManager();
    await manager.load();
    await manager.createFromMnemonic(ABANDON, PASSWORD);
    await manager.destroy();
    expect(manager.exists).toBe(false);
    expect(await db.get("vault", "record")).toBeUndefined();
  });

  it("opens a vault sealed with the production scrypt cost", async () => {
    counter += 1;
    const db = new WalletDb(`vault-test-${counter}`);
    const manager = new VaultManager(db);
    await manager.load();
    await manager.createFromMnemonic(ABANDON, PASSWORD);
    const record = await db.get<VaultRecord>("vault", "record");
    expect(record?.password.kdf).toEqual(DEFAULT_KDF);
    expect(DEFAULT_KDF.N).toBeGreaterThanOrEqual(2 ** 17);
    manager.lock();
    await manager.unlock(PASSWORD);
    expect(manager.isUnlocked).toBe(true);
  });
});

describe("password policy", () => {
  it("rejects short, common and repetitive passwords", () => {
    expect(assessPassword("short").ok).toBe(false);
    expect(assessPassword("mypassword123").ok).toBe(false);
    expect(assessPassword("aaaaaaaaaaaa").ok).toBe(false);
    expect(assessPassword("river-stone-74").ok).toBe(true);
    expect(assessPassword("Long River Stone 74 bridges!").score).toBe(3);
  });
});
