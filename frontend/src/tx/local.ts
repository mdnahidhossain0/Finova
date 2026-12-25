import type { Address, Hash, Hex } from "viem";

import type { FeeTier } from "../chains/fees";
import type { SecureKv } from "../lib/secure-kv";

export type LocalTxStatus = "pending" | "confirmed" | "failed" | "dropped";

/** A transaction this wallet submitted. Kept locally so it shows before the indexer sees it. */
export interface LocalTx {
  hash: Hash;
  chainId: number;
  from: Address;
  to?: Address;
  value: string;
  data?: Hex;
  gas: string;
  nonce: number;
  fee: SerializedFee;
  summary: string;
  origin: "send" | "walletconnect" | "speed-up" | "cancel" | "external";
  submittedAt: number;
  status: LocalTxStatus;
  replacedBy?: Hash;
}

export type SerializedFee =
  | { type: "eip1559"; maxFeePerGas: string; maxPriorityFeePerGas: string }
  | { type: "legacy"; gasPrice: string }
  | { type: "external" };

export function serializeFee(fee: FeeTier): SerializedFee {
  return fee.type === "eip1559"
    ? { type: "eip1559", maxFeePerGas: fee.maxFeePerGas.toString(), maxPriorityFeePerGas: fee.maxPriorityFeePerGas.toString() }
    : { type: "legacy", gasPrice: fee.gasPrice.toString() };
}

export function deserializeFee(fee: SerializedFee): FeeTier | null {
  if (fee.type === "eip1559") {
    const maxFeePerGas = BigInt(fee.maxFeePerGas);
    const maxPriorityFeePerGas = BigInt(fee.maxPriorityFeePerGas);
    return { type: "eip1559", maxFeePerGas, maxPriorityFeePerGas, expectedGasPrice: maxFeePerGas };
  }
  if (fee.type === "legacy") {
    const gasPrice = BigInt(fee.gasPrice);
    return { type: "legacy", gasPrice, expectedGasPrice: gasPrice };
  }
  return null;
}

const KEY = "localTransactions";
const MAX_STORED = 100;

export class LocalTxStore {
  private cache: LocalTx[] | null = null;

  constructor(private readonly kv: SecureKv) {}

  async all(): Promise<LocalTx[]> {
    if (!this.cache) this.cache = (await this.kv.get<LocalTx[]>(KEY)) ?? [];
    return this.cache;
  }

  private async save(next: LocalTx[]): Promise<void> {
    this.cache = next.slice(0, MAX_STORED);
    await this.kv.set(KEY, this.cache);
  }

  async add(tx: LocalTx): Promise<void> {
    const current = await this.all();
    await this.save([tx, ...current.filter((item) => item.hash !== tx.hash)]);
  }

  async update(hash: Hash, patch: Partial<LocalTx>): Promise<void> {
    const current = await this.all();
    await this.save(current.map((item) => (item.hash === hash ? { ...item, ...patch } : item)));
  }

  /** Drops the in-memory copy when the wallet locks. */
  forget(): void {
    this.cache = null;
  }
}
