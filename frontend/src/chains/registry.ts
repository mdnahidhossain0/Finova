import { type Chain, type PublicClient, createPublicClient, http } from "viem";
import { arbitrum, base, bsc, mainnet, optimism, polygon, sepolia } from "viem/chains";

import type { AppConfig, ChainConfig } from "../config";
import { WalletError } from "../lib/errors";

const VIEM_CHAINS: Record<number, Chain> = {
  [mainnet.id]: mainnet,
  [optimism.id]: optimism,
  [bsc.id]: bsc,
  [polygon.id]: polygon,
  [base.id]: base,
  [arbitrum.id]: arbitrum,
  [sepolia.id]: sepolia,
};

export const POLL_INTERVAL_MS = 12_000;

/** Networks the wallet supports, with viem clients that talk to the server relay. */
export class ChainRegistry {
  private readonly clients = new Map<number, PublicClient>();
  private readonly configs: ChainConfig[];

  constructor(private readonly config: AppConfig) {
    this.configs = config.chains.filter((chain) => VIEM_CHAINS[chain.id]);
  }

  list(): ChainConfig[] {
    return this.configs;
  }

  has(chainId: number): boolean {
    return this.configs.some((chain) => chain.id === chainId);
  }

  get(chainId: number): ChainConfig {
    const chain = this.configs.find((item) => item.id === chainId);
    if (!chain) throw new WalletError(`Network ${chainId} is not supported by this wallet.`, "unsupported_chain");
    return chain;
  }

  viemChain(chainId: number): Chain {
    this.get(chainId);
    return VIEM_CHAINS[chainId]!;
  }

  rpcUrl(chainId: number): string {
    return new URL(this.config.rpcUrl.replace("{chainId}", String(chainId)), window.location.origin).toString();
  }

  client(chainId: number): PublicClient {
    let client = this.clients.get(chainId);
    if (!client) {
      client = createPublicClient({
        chain: this.viemChain(chainId),
        pollingInterval: POLL_INTERVAL_MS,
        batch: { multicall: { wait: 16 } },
        transport: http(this.rpcUrl(chainId), {
          batch: { wait: 16, batchSize: 20 },
          retryCount: 2,
          timeout: 20_000,
          fetchOptions: {
            credentials: "same-origin",
            headers: { "X-CSRFToken": this.config.csrfToken, Accept: "application/json" },
          },
        }),
      }) as PublicClient;
      this.clients.set(chainId, client);
    }
    return client;
  }

  explorerTx(chainId: number, hash: string): string {
    return `${this.get(chainId).explorerUrl}/tx/${hash}`;
  }

  explorerAddress(chainId: number, address: string): string {
    return `${this.get(chainId).explorerUrl}/address/${address}`;
  }
}
