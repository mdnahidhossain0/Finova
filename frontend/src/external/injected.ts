/**
 * Browser-extension wallets (MetaMask and others) discovered through EIP-6963,
 * with the legacy `window.ethereum` as a fallback. They keep their own keys:
 * this wallet only asks them for addresses and to sign transactions.
 */
import { type Address, type Hash, type Hex, getAddress, isAddress, numberToHex } from "viem";

import type { ChainConfig } from "../config";
import { WalletError } from "../lib/errors";

export interface Eip1193Provider {
  request(args: { method: string; params?: unknown[] | object }): Promise<unknown>;
}

export interface InjectedWallet {
  rdns: string;
  name: string;
  /** Inline data-URI icon supplied by the extension; remote URLs are never loaded. */
  icon: string | null;
  provider: Eip1193Provider;
}

interface AnnounceDetail {
  info?: { uuid?: string; name?: string; icon?: string; rdns?: string };
  provider?: Eip1193Provider;
}

const LEGACY_RDNS = "legacy.window.ethereum";

export async function discoverInjectedWallets(waitMs = 250): Promise<InjectedWallet[]> {
  const found = new Map<string, InjectedWallet>();
  const onAnnounce = (event: Event) => {
    const detail = (event as CustomEvent<AnnounceDetail>).detail;
    if (!detail?.provider || typeof detail.provider.request !== "function" || !detail.info?.rdns) return;
    found.set(detail.info.rdns, {
      rdns: detail.info.rdns.slice(0, 100),
      name: (detail.info.name ?? "Browser wallet").slice(0, 40),
      icon: typeof detail.info.icon === "string" && /^data:image\/(png|svg\+xml|webp|jpeg);/.test(detail.info.icon) ? detail.info.icon : null,
      provider: detail.provider,
    });
  };
  window.addEventListener("eip6963:announceProvider", onAnnounce);
  window.dispatchEvent(new Event("eip6963:requestProvider"));
  await new Promise((resolve) => setTimeout(resolve, waitMs));
  window.removeEventListener("eip6963:announceProvider", onAnnounce);

  const legacy = (window as unknown as { ethereum?: Eip1193Provider & { isMetaMask?: boolean } }).ethereum;
  if (found.size === 0 && legacy && typeof legacy.request === "function") {
    found.set(LEGACY_RDNS, { rdns: LEGACY_RDNS, name: legacy.isMetaMask ? "MetaMask" : "Browser wallet", icon: null, provider: legacy });
  }
  return [...found.values()];
}

function providerErrorCode(error: unknown): number | undefined {
  return typeof error === "object" && error !== null && "code" in error ? Number((error as { code: unknown }).code) : undefined;
}

function translate(error: unknown, walletName: string): WalletError {
  const code = providerErrorCode(error);
  if (code === 4001) return new WalletError(`The request was rejected in ${walletName}.`, "user_rejected");
  if (code === -32002) return new WalletError(`${walletName} already has a request open. Open the extension to continue.`, "request_pending");
  const message = typeof error === "object" && error !== null && "message" in error ? String((error as { message: unknown }).message) : "";
  return new WalletError(message ? `${walletName}: ${message.slice(0, 200)}` : `${walletName} could not complete the request.`);
}

export async function requestAccounts(wallet: InjectedWallet): Promise<Address[]> {
  try {
    const accounts = (await wallet.provider.request({ method: "eth_requestAccounts" })) as unknown;
    if (!Array.isArray(accounts)) return [];
    return accounts.filter((item): item is string => typeof item === "string" && isAddress(item, { strict: false })).map((item) => getAddress(item));
  } catch (error) {
    throw translate(error, wallet.name);
  }
}

async function ensureChain(wallet: InjectedWallet, chain: ChainConfig): Promise<void> {
  const current = (await wallet.provider.request({ method: "eth_chainId" })) as string;
  if (Number(current) === chain.id) return;
  try {
    await wallet.provider.request({ method: "wallet_switchEthereumChain", params: [{ chainId: numberToHex(chain.id) }] });
  } catch (error) {
    if (providerErrorCode(error) === 4902) {
      throw new WalletError(`${chain.name} is not set up in ${wallet.name}. Add the network there, then try again.`, "unsupported_chain");
    }
    throw translate(error, wallet.name);
  }
}

/** Asks the external wallet to sign and broadcast. Fees are chosen in that wallet's own confirmation screen. */
export async function sendWithInjected(
  wallet: InjectedWallet,
  chain: ChainConfig,
  tx: { from: Address; to?: Address; value: bigint; data?: Hex },
): Promise<Hash> {
  try {
    const accounts = (await wallet.provider.request({ method: "eth_accounts" })) as string[];
    if (!accounts.some((account) => account.toLowerCase() === tx.from.toLowerCase())) {
      const granted = await requestAccounts(wallet);
      if (!granted.includes(tx.from)) {
        throw new WalletError(`Select the account ${tx.from.slice(0, 8)}… in ${wallet.name} and try again.`, "account_unavailable");
      }
    }
    await ensureChain(wallet, chain);
    const hash = await wallet.provider.request({
      method: "eth_sendTransaction",
      params: [{ from: tx.from, to: tx.to, value: numberToHex(tx.value), data: tx.data }],
    });
    if (typeof hash !== "string" || !/^0x[0-9a-f]{64}$/i.test(hash)) throw new WalletError(`${wallet.name} did not return a transaction hash.`);
    return hash as Hash;
  } catch (error) {
    if (error instanceof WalletError) throw error;
    throw translate(error, wallet.name);
  }
}
