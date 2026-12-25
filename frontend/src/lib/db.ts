/** Minimal promise wrapper over IndexedDB. One database per signed-in user namespace. */

export type StoreName = "vault" | "kv";
const STORES: StoreName[] = ["vault", "kv"];

function promisify<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error("Browser storage request failed."));
  });
}

export class WalletDb {
  private opening: Promise<IDBDatabase> | null = null;

  constructor(private readonly name: string) {}

  private open(): Promise<IDBDatabase> {
    if (!this.opening) {
      this.opening = new Promise((resolve, reject) => {
        if (typeof indexedDB === "undefined") {
          reject(new Error("This browser does not provide IndexedDB, which the wallet needs to store your encrypted vault."));
          return;
        }
        const request = indexedDB.open(this.name, 1);
        request.onupgradeneeded = () => {
          for (const store of STORES) {
            if (!request.result.objectStoreNames.contains(store)) request.result.createObjectStore(store);
          }
        };
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error ?? new Error("Could not open browser storage."));
        request.onblocked = () => reject(new Error("Browser storage is blocked by another tab."));
      });
      this.opening.catch(() => {
        this.opening = null;
      });
    }
    return this.opening;
  }

  async get<T>(store: StoreName, key: string): Promise<T | undefined> {
    const db = await this.open();
    return promisify(db.transaction(store, "readonly").objectStore(store).get(key)) as Promise<T | undefined>;
  }

  async set(store: StoreName, key: string, value: unknown): Promise<void> {
    const db = await this.open();
    const tx = db.transaction(store, "readwrite");
    tx.objectStore(store).put(value, key);
    await new Promise<void>((resolve, reject) => {
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error ?? new Error("Could not write to browser storage."));
      tx.onabort = () => reject(tx.error ?? new Error("Browser storage write was aborted."));
    });
  }

  async delete(store: StoreName, key: string): Promise<void> {
    const db = await this.open();
    await promisify(db.transaction(store, "readwrite").objectStore(store).delete(key));
  }

  async destroy(): Promise<void> {
    if (this.opening) {
      try {
        (await this.opening).close();
      } catch {
        /* already closed */
      }
      this.opening = null;
    }
    await new Promise<void>((resolve, reject) => {
      const request = indexedDB.deleteDatabase(this.name);
      request.onsuccess = () => resolve();
      request.onerror = () => reject(request.error ?? new Error("Could not delete browser storage."));
      request.onblocked = () => resolve();
    });
  }
}
