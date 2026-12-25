import { type Address, type Hex, getAddress } from "viem";
import type { LocalAccount } from "viem/accounts";

import { type Bytes, fromUtf8, randomId, utf8, wipe } from "../lib/bytes";
import type { WalletDb } from "../lib/db";
import { DEFAULT_KDF, DecryptionError, type KdfParams, type Sealed, open, seal } from "./crypto";
import { accountFromPrivateKey, deriveAccount, parseMnemonic, parsePrivateKey } from "./keys";
import {
  type AccountMeta,
  type Keyring,
  type VaultPayload,
  type VaultRecord,
  VAULT_VERSION,
  attachPasskey,
  changePassword,
  createRecord,
  detachPasskey,
  unlockWithPasskeySecret,
  unlockWithPassword,
  updatePayload,
} from "./record";

const RECORD_KEY = "record";
const DATA_CONTEXT = "agentwallet-vault-v1:app-data";

export class WrongPasswordError extends Error {
  constructor() {
    super("That password is not correct.");
    this.name = "WrongPasswordError";
  }
}

export class VaultLockedError extends Error {
  constructor() {
    super("The wallet is locked. Unlock it to continue.");
    this.name = "VaultLockedError";
  }
}

type Listener = () => void;

/**
 * Owns the encrypted vault and, while unlocked, the decrypted secrets. Secrets
 * exist only in this object's private fields and are dropped on lock().
 */
export class VaultManager {
  private record: VaultRecord | null = null;
  private dataKey: Bytes | null = null;
  private payload: VaultPayload | null = null;
  private readonly signers = new Map<string, LocalAccount>();
  private readonly listeners = new Set<Listener>();

  constructor(
    private readonly db: WalletDb,
    private readonly kdf: KdfParams = DEFAULT_KDF,
  ) {}

  subscribe(listener: Listener): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  private emit(): void {
    for (const listener of this.listeners) listener();
  }

  async load(): Promise<void> {
    this.record = (await this.db.get<VaultRecord>("vault", RECORD_KEY)) ?? null;
    this.emit();
  }

  get exists(): boolean {
    return this.record !== null;
  }

  get isUnlocked(): boolean {
    return this.payload !== null;
  }

  get passkey(): { credentialId: string; prfSalt: string } | null {
    return this.record?.passkey ? { credentialId: this.record.passkey.credentialId, prfSalt: this.record.passkey.prfSalt } : null;
  }

  get hasRecoveryPhrase(): boolean {
    return this.requirePayload().keyrings.some((keyring) => keyring.type === "hd");
  }

  accounts(): AccountMeta[] {
    return this.payload ? this.payload.accounts.map((account) => ({ ...account })) : [];
  }

  private requirePayload(): VaultPayload {
    if (!this.payload) throw new VaultLockedError();
    return this.payload;
  }

  private async persist(next: VaultPayload): Promise<void> {
    if (!this.record || !this.dataKey) throw new VaultLockedError();
    const record = await updatePayload(this.record, this.dataKey, next);
    await this.db.set("vault", RECORD_KEY, record);
    this.record = record;
    this.payload = next;
    this.emit();
  }

  private async initialise(payload: VaultPayload, password: string): Promise<void> {
    if (this.record) throw new Error("A wallet already exists in this browser. Remove it before creating another.");
    const { record, dataKey } = await createRecord(payload, password, this.kdf);
    await this.db.set("vault", RECORD_KEY, record);
    this.record = record;
    this.dataKey = dataKey;
    this.payload = payload;
    this.emit();
  }

  async createFromMnemonic(mnemonicInput: string, password: string): Promise<AccountMeta> {
    const mnemonic = parseMnemonic(mnemonicInput);
    const keyringId = randomId();
    const account: AccountMeta = {
      id: randomId(),
      address: deriveAccount(mnemonic, 0).address,
      name: "Account 1",
      kind: "hd",
      keyringId,
      index: 0,
    };
    await this.initialise(
      { version: VAULT_VERSION, keyrings: [{ id: keyringId, type: "hd", mnemonic, nextIndex: 1 }], accounts: [account], createdAt: Date.now() },
      password,
    );
    return account;
  }

  async createFromPrivateKey(privateKeyInput: string, password: string): Promise<AccountMeta> {
    const privateKey = parsePrivateKey(privateKeyInput);
    const keyringId = randomId();
    const account: AccountMeta = {
      id: randomId(),
      address: accountFromPrivateKey(privateKey).address,
      name: "Imported account",
      kind: "key",
      keyringId,
    };
    await this.initialise(
      { version: VAULT_VERSION, keyrings: [{ id: keyringId, type: "key", privateKey }], accounts: [account], createdAt: Date.now() },
      password,
    );
    return account;
  }

  async unlock(password: string): Promise<void> {
    if (!this.record) throw new Error("No wallet exists in this browser yet.");
    try {
      const { dataKey, payload } = await unlockWithPassword(this.record, password);
      this.dataKey = dataKey;
      this.payload = payload;
    } catch (error) {
      if (error instanceof DecryptionError) throw new WrongPasswordError();
      throw error;
    }
    this.emit();
  }

  async unlockWithPasskey(prfOutput: Uint8Array): Promise<void> {
    if (!this.record) throw new Error("No wallet exists in this browser yet.");
    try {
      const { dataKey, payload } = await unlockWithPasskeySecret(this.record, prfOutput);
      this.dataKey = dataKey;
      this.payload = payload;
    } catch (error) {
      if (error instanceof DecryptionError) {
        throw new Error("This passkey no longer matches the wallet. Unlock with your password and set up biometric unlock again.");
      }
      throw error;
    } finally {
      wipe(prfOutput);
    }
    this.emit();
  }

  lock(): void {
    wipe(this.dataKey);
    this.dataKey = null;
    this.payload = null;
    this.signers.clear();
    this.emit();
  }

  /** Throws WrongPasswordError unless the password opens the vault. */
  async verifyPassword(password: string): Promise<void> {
    if (!this.record) throw new Error("No wallet exists in this browser yet.");
    try {
      const { dataKey } = await unlockWithPassword(this.record, password);
      wipe(dataKey);
    } catch (error) {
      if (error instanceof DecryptionError) throw new WrongPasswordError();
      throw error;
    }
  }

  async addDerivedAccount(name?: string): Promise<AccountMeta> {
    const payload = this.requirePayload();
    const keyring = payload.keyrings.find((item): item is Extract<Keyring, { type: "hd" }> => item.type === "hd");
    if (!keyring) throw new Error("This wallet has no recovery phrase, so new accounts cannot be derived. Import a private key instead.");
    let index = keyring.nextIndex;
    let address = deriveAccount(keyring.mnemonic, index).address;
    while (payload.accounts.some((account) => account.address === address)) {
      index += 1;
      address = deriveAccount(keyring.mnemonic, index).address;
    }
    const account: AccountMeta = {
      id: randomId(),
      address,
      name: name?.trim() || `Account ${payload.accounts.filter((item) => item.kind === "hd").length + 1}`,
      kind: "hd",
      keyringId: keyring.id,
      index,
    };
    await this.persist({
      ...payload,
      keyrings: payload.keyrings.map((item) => (item.id === keyring.id ? { ...keyring, nextIndex: index + 1 } : item)),
      accounts: [...payload.accounts, account],
    });
    return account;
  }

  async importPrivateKey(privateKeyInput: string, name?: string): Promise<AccountMeta> {
    const payload = this.requirePayload();
    const privateKey = parsePrivateKey(privateKeyInput);
    const address = accountFromPrivateKey(privateKey).address;
    const existing = payload.accounts.find((account) => account.address === address);
    if (existing && existing.kind !== "external") throw new Error("This account is already in the wallet.");
    const keyringId = randomId();
    const account: AccountMeta = { id: randomId(), address, name: name?.trim() || "Imported account", kind: "key", keyringId };
    await this.persist({
      ...payload,
      keyrings: [...payload.keyrings, { id: keyringId, type: "key", privateKey }],
      // A local key supersedes a watch/external entry for the same address.
      accounts: [...payload.accounts.filter((item) => item.address !== address), account],
    });
    return account;
  }

  async addExternalAccount(addressInput: string, name: string, rdns: string): Promise<AccountMeta> {
    const payload = this.requirePayload();
    const address: Address = getAddress(addressInput);
    const existing = payload.accounts.find((account) => account.address === address);
    if (existing) return existing;
    const account: AccountMeta = { id: randomId(), address, name: name.trim() || "External wallet", kind: "external", rdns };
    await this.persist({ ...payload, accounts: [...payload.accounts, account] });
    return account;
  }

  async renameAccount(id: string, name: string): Promise<void> {
    const payload = this.requirePayload();
    const trimmed = name.trim().slice(0, 40);
    if (!trimmed) throw new Error("Enter a name for the account.");
    await this.persist({ ...payload, accounts: payload.accounts.map((account) => (account.id === id ? { ...account, name: trimmed } : account)) });
  }

  async removeAccount(id: string): Promise<void> {
    const payload = this.requirePayload();
    const account = payload.accounts.find((item) => item.id === id);
    if (!account) return;
    if (payload.accounts.length === 1) throw new Error("A wallet needs at least one account.");
    this.signers.delete(id);
    await this.persist({
      ...payload,
      // Imported keys are deleted with their account; the recovery phrase keyring stays.
      keyrings: payload.keyrings.filter((keyring) => !(account.kind === "key" && keyring.id === account.keyringId)),
      accounts: payload.accounts.filter((item) => item.id !== id),
    });
  }

  /** Local signer for an account. External accounts sign in their own wallet and have none. */
  signer(id: string): LocalAccount {
    const payload = this.requirePayload();
    const cached = this.signers.get(id);
    if (cached) return cached;
    const account = payload.accounts.find((item) => item.id === id);
    if (!account) throw new Error("Account not found.");
    if (account.kind === "external") throw new Error("This account signs in its own wallet app.");
    const keyring = payload.keyrings.find((item) => item.id === account.keyringId);
    if (!keyring) throw new Error("The key for this account is missing from the vault.");
    const signer = keyring.type === "hd" ? deriveAccount(keyring.mnemonic, account.index ?? 0) : accountFromPrivateKey(keyring.privateKey);
    if (signer.address !== account.address) throw new Error("Derived key does not match the stored address. The vault may be corrupted.");
    this.signers.set(id, signer);
    return signer;
  }

  async revealMnemonic(password: string): Promise<string> {
    await this.verifyPassword(password);
    const keyring = this.requirePayload().keyrings.find((item) => item.type === "hd");
    if (!keyring || keyring.type !== "hd") throw new Error("This wallet was created from a private key and has no recovery phrase.");
    return keyring.mnemonic;
  }

  async exportPrivateKey(id: string, password: string): Promise<Hex> {
    await this.verifyPassword(password);
    const payload = this.requirePayload();
    const account = payload.accounts.find((item) => item.id === id);
    if (!account || account.kind === "external") throw new Error("This account's key is held by an external wallet.");
    const keyring = payload.keyrings.find((item) => item.id === account.keyringId);
    if (!keyring) throw new Error("The key for this account is missing from the vault.");
    if (keyring.type === "key") return keyring.privateKey;
    const hdKey = deriveAccount(keyring.mnemonic, account.index ?? 0).getHdKey();
    if (!hdKey.privateKey) throw new Error("Could not derive the private key.");
    return `0x${Array.from(hdKey.privateKey, (byte) => byte.toString(16).padStart(2, "0")).join("")}`;
  }

  async changePassword(currentPassword: string, nextPassword: string): Promise<void> {
    await this.verifyPassword(currentPassword);
    if (!this.record || !this.dataKey) throw new VaultLockedError();
    const record = await changePassword(this.record, this.dataKey, nextPassword, this.kdf);
    await this.db.set("vault", RECORD_KEY, record);
    this.record = record;
    this.emit();
  }

  async enablePasskey(enrollment: { credentialId: string; prfSalt: string; prfOutput: Uint8Array }): Promise<void> {
    if (!this.record || !this.dataKey) throw new VaultLockedError();
    try {
      const record = await attachPasskey(this.record, this.dataKey, enrollment);
      await this.db.set("vault", RECORD_KEY, record);
      this.record = record;
    } finally {
      wipe(enrollment.prfOutput);
    }
    this.emit();
  }

  async disablePasskey(): Promise<void> {
    if (!this.record) return;
    const record = detachPasskey(this.record);
    await this.db.set("vault", RECORD_KEY, record);
    this.record = record;
    this.emit();
  }

  /** Encrypts app data (activity, token lists) with the vault key so a locked browser reveals nothing. */
  async sealJson(value: unknown): Promise<Sealed> {
    if (!this.dataKey) throw new VaultLockedError();
    return seal(this.dataKey, utf8(JSON.stringify(value)), DATA_CONTEXT);
  }

  async openJson<T>(sealed: Sealed): Promise<T> {
    if (!this.dataKey) throw new VaultLockedError();
    return JSON.parse(fromUtf8(await open(this.dataKey, sealed, DATA_CONTEXT))) as T;
  }

  /** Permanently deletes the encrypted vault from this browser. */
  async destroy(): Promise<void> {
    this.lock();
    await this.db.delete("vault", RECORD_KEY);
    this.record = null;
    this.emit();
  }
}
