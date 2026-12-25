import type { Sealed } from "../vault/crypto";
import type { VaultManager } from "../vault/manager";
import type { WalletDb } from "./db";

/** Key-value storage whose values are encrypted with the vault key. Usable only while unlocked. */
export class SecureKv {
  constructor(
    private readonly db: WalletDb,
    private readonly vault: VaultManager,
  ) {}

  async get<T>(key: string): Promise<T | undefined> {
    const sealed = await this.db.get<Sealed>("kv", `secure:${key}`);
    if (!sealed) return undefined;
    try {
      return await this.vault.openJson<T>(sealed);
    } catch {
      // Written under a previous vault key (wallet was replaced): treat as absent.
      return undefined;
    }
  }

  async set(key: string, value: unknown): Promise<void> {
    await this.db.set("kv", `secure:${key}`, await this.vault.sealJson(value));
  }
}
