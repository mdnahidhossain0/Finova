import { type Address, type Hash, type Hex, TransactionReceiptNotFoundError, getAddress, isAddress } from "viem";

import { type Portfolio, loadPortfolio, readTokenMetadata } from "../assets/portfolio";
import { type Token, curatedTokens, tokenKey } from "../assets/tokens";
import { type FeeQuote, type FeeTierName, bumpFee, quoteFees } from "../chains/fees";
import { ChainRegistry, POLL_INTERVAL_MS } from "../chains/registry";
import type { AppConfig } from "../config";
import { type InjectedWallet, discoverInjectedWallets, requestAccounts, sendWithInjected } from "../external/injected";
import { WalletDb } from "../lib/db";
import { WalletError, describeError } from "../lib/errors";
import { SecureKv } from "../lib/secure-kv";
import { type HistoryEntry, fetchHistory } from "../tx/history";
import { type LocalTx, LocalTxStore, deserializeFee, serializeFee } from "../tx/local";
import { type PreparedTx, type TxRequest, prepareTx, signAndBroadcast } from "../tx/prepare";
import { VaultManager } from "../vault/manager";
import { enrollPasskey, evaluatePasskey, isPasskeyUnlockAvailable } from "../vault/passkey";
import type { AccountMeta } from "../vault/record";
import { type ParsedRequest, RPC_ERRORS, parseRequest } from "../walletconnect/requests";
import { WalletConnectService, type WcProposal, type WcRequest, type WcSession } from "../walletconnect/service";

export interface Loadable<T> {
  status: "idle" | "loading" | "ready" | "error";
  data?: T;
  error?: string;
}

export interface PendingDappRequest {
  request: WcRequest;
  parsed: Exclude<ParsedRequest, { kind: "invalid" } | { kind: "switch-chain" }>;
}

export interface AppState {
  phase: "loading" | "fatal" | "onboarding" | "locked" | "unlocked";
  fatal?: string;
  accounts: AccountMeta[];
  activeAccountId: string | null;
  chainId: number;
  showTestnets: boolean;
  autoLockMinutes: number;
  passkeyEnabled: boolean;
  passkeyAvailable: boolean;
  hasRecoveryPhrase: boolean;
  portfolio: Loadable<Portfolio>;
  history: Loadable<HistoryEntry[]>;
  localTxs: LocalTx[];
  customTokens: Token[];
  hiddenTokens: string[];
  blockNumber: bigint | null;
  lastSyncAt: number | null;
  syncError: string | null;
  wc: {
    status: "unconfigured" | "kyc-required" | "off" | "starting" | "ready" | "error";
    error?: string;
    sessions: WcSession[];
    proposal: WcProposal | null;
    request: PendingDappRequest | null;
  };
}

interface Prefs {
  chainId?: number;
  showTestnets?: boolean;
  autoLockMinutes?: number;
}

const HISTORY_REFRESH_MS = 60_000;
const DROPPED_GRACE_MS = 90_000;

type Listener = () => void;

function notify(message: string, type: "success" | "error" = "success"): void {
  const toast = (window as unknown as { showToast?: (message: string, type?: string) => void }).showToast;
  if (toast) toast(message, type);
}

export class WalletController {
  readonly registry: ChainRegistry;
  readonly vault: VaultManager;
  private readonly db: WalletDb;
  private readonly kv: SecureKv;
  private readonly localTxs: LocalTxStore;
  private readonly listeners = new Set<Listener>();
  private readonly metadataCache = new Map<string, Token>();
  private readonly injected = new Map<string, InjectedWallet>();
  private wc: WalletConnectService | null = null;
  private dappQueue: PendingDappRequest[] = [];
  private unwatch: (() => void) | null = null;
  private idleTimer: number | null = null;
  private refreshing = false;
  private refreshCount = 0;
  private lastHistoryAt = 0;
  private generation = 0;
  state: AppState;

  constructor(readonly config: AppConfig) {
    this.registry = new ChainRegistry(config);
    this.db = new WalletDb(`agentwallet-web3-${config.vaultNamespace}`);
    this.vault = new VaultManager(this.db);
    this.kv = new SecureKv(this.db, this.vault);
    this.localTxs = new LocalTxStore(this.kv);
    const defaultChain = this.registry.list().find((chain) => !chain.testnet) ?? this.registry.list()[0]!;
    this.state = {
      phase: "loading",
      accounts: [],
      activeAccountId: null,
      chainId: defaultChain.id,
      showTestnets: false,
      autoLockMinutes: 5,
      passkeyEnabled: false,
      passkeyAvailable: false,
      hasRecoveryPhrase: false,
      portfolio: { status: "idle" },
      history: { status: "idle" },
      localTxs: [],
      customTokens: [],
      hiddenTokens: [],
      blockNumber: null,
      lastSyncAt: null,
      syncError: null,
      wc: { status: config.reownProjectId ? (config.canBroadcast ? "off" : "kyc-required") : "unconfigured", sessions: [], proposal: null, request: null },
    };
  }

  // --- store plumbing ---------------------------------------------------

  subscribe = (listener: Listener): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  getState = (): AppState => this.state;

  private set(patch: Partial<AppState>): void {
    this.state = { ...this.state, ...patch };
    for (const listener of this.listeners) listener();
  }

  private setWc(patch: Partial<AppState["wc"]>): void {
    this.set({ wc: { ...this.state.wc, ...patch } });
  }

  get activeAccount(): AccountMeta | null {
    return this.state.accounts.find((account) => account.id === this.state.activeAccountId) ?? null;
  }

  // --- lifecycle --------------------------------------------------------

  async init(): Promise<void> {
    try {
      const prefs = (await this.db.get<Prefs>("kv", "prefs")) ?? {};
      await this.vault.load();
      const passkeyAvailable = await isPasskeyUnlockAvailable();
      const showTestnets = prefs.showTestnets ?? false;
      const chainId = prefs.chainId && this.registry.has(prefs.chainId) && (showTestnets || !this.registry.get(prefs.chainId).testnet) ? prefs.chainId : this.state.chainId;
      this.set({
        phase: this.vault.exists ? "locked" : "onboarding",
        chainId,
        showTestnets,
        autoLockMinutes: prefs.autoLockMinutes ?? 5,
        passkeyAvailable,
        passkeyEnabled: this.vault.passkey !== null,
      });
      document.addEventListener("visibilitychange", this.onVisibility);
      for (const event of ["pointerdown", "keydown"] as const) window.addEventListener(event, this.armIdleTimer, { passive: true });
    } catch (error) {
      this.set({ phase: "fatal", fatal: describeError(error) });
    }
  }

  private async savePrefs(): Promise<void> {
    const prefs: Prefs = { chainId: this.state.chainId, showTestnets: this.state.showTestnets, autoLockMinutes: this.state.autoLockMinutes };
    await this.db.set("kv", "prefs", prefs);
  }

  private async afterUnlock(preferredAccountId?: string): Promise<void> {
    const accounts = this.vault.accounts();
    const [customTokens, hiddenTokens, storedActive, localTxs] = await Promise.all([
      this.kv.get<Token[]>("customTokens"),
      this.kv.get<string[]>("hiddenTokens"),
      this.kv.get<string>("activeAccountId"),
      this.localTxs.all(),
    ]);
    const wanted = preferredAccountId ?? storedActive;
    const activeAccountId = accounts.find((account) => account.id === wanted)?.id ?? accounts[0]?.id ?? null;
    this.generation += 1;
    this.set({
      phase: "unlocked",
      accounts,
      activeAccountId,
      customTokens: customTokens ?? [],
      hiddenTokens: hiddenTokens ?? [],
      localTxs: [...localTxs],
      hasRecoveryPhrase: this.vault.hasRecoveryPhrase,
      passkeyEnabled: this.vault.passkey !== null,
      portfolio: { status: "idle" },
      history: { status: "idle" },
    });
    this.armIdleTimer();
    this.startSync();
    void this.startWalletConnect();
  }

  async createWallet(mnemonic: string, password: string): Promise<void> {
    const account = await this.vault.createFromMnemonic(mnemonic, password);
    await this.afterUnlock(account.id);
  }

  async importPrivateKeyWallet(privateKey: string, password: string): Promise<void> {
    const account = await this.vault.createFromPrivateKey(privateKey, password);
    await this.afterUnlock(account.id);
  }

  async unlock(password: string): Promise<void> {
    await this.vault.unlock(password);
    await this.afterUnlock();
  }

  async unlockWithBiometrics(): Promise<void> {
    const passkey = this.vault.passkey;
    if (!passkey) throw new WalletError("Biometric unlock is not set up for this wallet.");
    const secret = await evaluatePasskey(passkey.credentialId, passkey.prfSalt);
    await this.vault.unlockWithPasskey(secret);
    await this.afterUnlock();
  }

  lock = (): void => {
    if (this.state.phase !== "unlocked") return;
    this.stopSync();
    if (this.idleTimer !== null) window.clearTimeout(this.idleTimer);
    this.idleTimer = null;
    this.vault.lock();
    this.localTxs.forget();
    this.metadataCache.clear();
    this.generation += 1;
    this.set({
      phase: "locked",
      accounts: [],
      activeAccountId: null,
      portfolio: { status: "idle" },
      history: { status: "idle" },
      localTxs: [],
      customTokens: [],
      hiddenTokens: [],
      blockNumber: null,
      wc: { ...this.state.wc, proposal: null, request: null },
    });
  };

  private armIdleTimer = (): void => {
    if (this.state.phase !== "unlocked") return;
    if (this.idleTimer !== null) window.clearTimeout(this.idleTimer);
    this.idleTimer = window.setTimeout(() => {
      this.lock();
      notify("Wallet locked after inactivity.");
    }, this.state.autoLockMinutes * 60_000);
  };

  private onVisibility = (): void => {
    if (this.state.phase !== "unlocked") return;
    if (document.hidden) this.stopSync();
    else this.startSync();
  };

  // --- live sync --------------------------------------------------------

  private startSync(): void {
    this.stopSync();
    if (this.state.phase !== "unlocked" || !this.activeAccount || document.hidden) return;
    if (!this.config.providerConfigured) {
      this.set({ syncError: "The blockchain data provider is not configured on this server, so balances cannot be loaded." });
      return;
    }
    const chainId = this.state.chainId;
    const generation = this.generation;
    this.refreshCount = 0;
    this.unwatch = this.registry.client(chainId).watchBlockNumber({
      emitOnBegin: true,
      poll: true,
      pollingInterval: POLL_INTERVAL_MS,
      onBlockNumber: (blockNumber) => {
        if (generation !== this.generation || chainId !== this.state.chainId) return;
        this.set({ blockNumber, lastSyncAt: Date.now(), syncError: null });
        void this.refresh();
      },
      onError: (error) => {
        if (generation === this.generation) this.set({ syncError: describeError(error) });
      },
    });
  }

  private stopSync(): void {
    this.unwatch?.();
    this.unwatch = null;
  }

  /** Reloads balances, pending transactions and (periodically) history for the active account and network. */
  async refresh(options: { force?: boolean } = {}): Promise<void> {
    const account = this.activeAccount;
    if (this.state.phase !== "unlocked" || !account || (this.refreshing && !options.force)) return;
    this.refreshing = true;
    const generation = this.generation;
    const chainId = this.state.chainId;
    const current = () => generation === this.generation && chainId === this.state.chainId && account.id === this.state.activeAccountId;
    try {
      if (this.state.portfolio.status !== "ready") this.set({ portfolio: { ...this.state.portfolio, status: "loading" } });
      const discover = options.force === true || this.refreshCount % 5 === 0;
      this.refreshCount += 1;
      try {
        const previous = this.state.portfolio.data;
        const portfolio = await loadPortfolio(this.registry.client(chainId), chainId, account.address, this.state.customTokens, this.metadataCache, { discover });
        if (!discover && previous && previous.chainId === chainId && previous.address === account.address) {
          // Keep auto-discovered tokens between discovery passes.
          const known = new Set(portfolio.tokens.map((item) => tokenKey(item.token)));
          portfolio.tokens.push(...previous.tokens.filter((item) => item.token.source === "discovered" && !known.has(tokenKey(item.token))));
          portfolio.discoveryNote = previous.discoveryNote;
        }
        if (current()) this.set({ portfolio: { status: "ready", data: portfolio }, syncError: null });
      } catch (error) {
        if (current()) this.set({ portfolio: { status: this.state.portfolio.data ? "ready" : "error", data: this.state.portfolio.data, error: describeError(error) } });
      }
      const confirmedSomething = await this.checkPending();
      if (current() && (options.force || confirmedSomething || Date.now() - this.lastHistoryAt > HISTORY_REFRESH_MS || this.state.history.status === "idle")) {
        await this.refreshHistory();
      }
    } finally {
      this.refreshing = false;
    }
  }

  private trustedTokenKeys(chainId: number): Set<string> {
    return new Set([...curatedTokens(chainId), ...this.state.customTokens.filter((token) => token.chainId === chainId)].map(tokenKey));
  }

  private async refreshHistory(): Promise<void> {
    const account = this.activeAccount;
    if (!account) return;
    const generation = this.generation;
    const chainId = this.state.chainId;
    this.lastHistoryAt = Date.now();
    if (this.state.history.status !== "ready") this.set({ history: { ...this.state.history, status: "loading" } });
    try {
      const entries = await fetchHistory(this.registry.client(chainId), chainId, account.address, this.registry.get(chainId).nativeSymbol, this.trustedTokenKeys(chainId));
      if (generation === this.generation && chainId === this.state.chainId && account.id === this.state.activeAccountId) {
        this.set({ history: { status: "ready", data: entries } });
      }
    } catch (error) {
      if (generation === this.generation && chainId === this.state.chainId) {
        this.set({ history: { status: "error", data: undefined, error: `Transaction history is unavailable on this network right now (${describeError(error)}). Your submitted transactions are still listed, and the block explorer has the full record.` } });
      }
    }
  }

  /** Updates locally tracked transactions from receipts. Returns true if any reached a final state. */
  private async checkPending(): Promise<boolean> {
    const pending = (await this.localTxs.all()).filter((tx) => tx.status === "pending" && this.registry.has(tx.chainId));
    if (pending.length === 0) return false;
    let changed = false;
    await Promise.all(
      pending.map(async (tx) => {
        const client = this.registry.client(tx.chainId);
        try {
          const receipt = await client.getTransactionReceipt({ hash: tx.hash });
          const status = receipt.status === "success" ? "confirmed" : "failed";
          await this.localTxs.update(tx.hash, { status });
          changed = true;
          notify(status === "confirmed" ? `Confirmed: ${tx.summary}` : `Failed on-chain: ${tx.summary}`, status === "confirmed" ? "success" : "error");
        } catch (error) {
          if (!(error instanceof TransactionReceiptNotFoundError)) return;
          if (Date.now() - tx.submittedAt < DROPPED_GRACE_MS) return;
          // No receipt and the account's confirmed nonce has moved past it: another transaction took its place.
          const confirmedNonce = await client.getTransactionCount({ address: tx.from, blockTag: "latest" }).catch(() => null);
          if (confirmedNonce !== null && confirmedNonce > tx.nonce) {
            const receipt = await client.getTransactionReceipt({ hash: tx.hash }).catch(() => null);
            await this.localTxs.update(tx.hash, { status: receipt ? (receipt.status === "success" ? "confirmed" : "failed") : "dropped" });
            changed = true;
          }
        }
      }),
    );
    if (changed && this.state.phase === "unlocked") this.set({ localTxs: [...(await this.localTxs.all())] });
    return changed;
  }

  // --- accounts, networks, tokens --------------------------------------

  async setChain(chainId: number): Promise<void> {
    this.registry.get(chainId);
    if (chainId === this.state.chainId) return;
    this.generation += 1;
    this.set({ chainId, portfolio: { status: "idle" }, history: { status: "idle" }, blockNumber: null, syncError: null });
    await this.savePrefs();
    this.startSync();
  }

  async setActiveAccount(id: string): Promise<void> {
    if (!this.state.accounts.some((account) => account.id === id) || id === this.state.activeAccountId) return;
    this.generation += 1;
    this.set({ activeAccountId: id, portfolio: { status: "idle" }, history: { status: "idle" } });
    await this.kv.set("activeAccountId", id);
    this.startSync();
  }

  private syncAccounts(): void {
    const accounts = this.vault.accounts();
    const activeAccountId = accounts.some((account) => account.id === this.state.activeAccountId) ? this.state.activeAccountId : (accounts[0]?.id ?? null);
    this.set({ accounts, activeAccountId, hasRecoveryPhrase: this.vault.hasRecoveryPhrase });
  }

  async addAccount(): Promise<void> {
    const account = await this.vault.addDerivedAccount();
    this.syncAccounts();
    await this.setActiveAccount(account.id);
  }

  async importAccount(privateKey: string, name: string): Promise<void> {
    const account = await this.vault.importPrivateKey(privateKey, name);
    this.syncAccounts();
    await this.setActiveAccount(account.id);
  }

  async renameAccount(id: string, name: string): Promise<void> {
    await this.vault.renameAccount(id, name);
    this.syncAccounts();
  }

  async removeAccount(id: string): Promise<void> {
    const wasActive = id === this.state.activeAccountId;
    await this.vault.removeAccount(id);
    if (wasActive) this.generation += 1;
    this.syncAccounts();
    if (wasActive) {
      this.set({ portfolio: { status: "idle" }, history: { status: "idle" } });
      this.startSync();
    }
  }

  async setShowTestnets(showTestnets: boolean): Promise<void> {
    this.set({ showTestnets });
    if (!showTestnets && this.registry.get(this.state.chainId).testnet) {
      await this.setChain(this.registry.list().find((chain) => !chain.testnet)!.id);
    }
    await this.savePrefs();
  }

  async setAutoLockMinutes(minutes: number): Promise<void> {
    this.set({ autoLockMinutes: Math.min(60, Math.max(1, Math.round(minutes))) });
    await this.savePrefs();
    this.armIdleTimer();
  }

  async addCustomToken(addressInput: string): Promise<Token> {
    const chainId = this.state.chainId;
    const token = await readTokenMetadata(this.registry.client(chainId), chainId, addressInput);
    if (curatedTokens(chainId).some((item) => item.address === token.address)) throw new WalletError(`${token.symbol} is already in your list.`);
    const customTokens = [...this.state.customTokens.filter((item) => tokenKey(item) !== tokenKey(token)), token];
    const hiddenTokens = this.state.hiddenTokens.filter((key) => key !== tokenKey(token));
    this.set({ customTokens, hiddenTokens });
    await Promise.all([this.kv.set("customTokens", customTokens), this.kv.set("hiddenTokens", hiddenTokens)]);
    void this.refresh({ force: true });
    return token;
  }

  /** Marks an auto-discovered token as reviewed so it moves to the main list. */
  async trustToken(token: Token): Promise<void> {
    const customTokens = [...this.state.customTokens.filter((item) => tokenKey(item) !== tokenKey(token)), { ...token, trusted: true, source: "custom" as const }];
    this.set({ customTokens });
    await this.kv.set("customTokens", customTokens);
    void this.refresh({ force: true });
  }

  async hideToken(token: Token): Promise<void> {
    const key = tokenKey(token);
    const customTokens = this.state.customTokens.filter((item) => tokenKey(item) !== key);
    const hiddenTokens = [...new Set([...this.state.hiddenTokens, key])];
    this.set({ customTokens, hiddenTokens });
    await Promise.all([this.kv.set("customTokens", customTokens), this.kv.set("hiddenTokens", hiddenTokens)]);
    void this.refresh({ force: true });
  }

  // --- sending ----------------------------------------------------------

  private assertCanBroadcast(): void {
    if (!this.config.canBroadcast) throw new WalletError("Complete identity verification (KYC) before sending transactions.", "kyc_required");
  }

  async quote(chainId: number): Promise<FeeQuote> {
    return quoteFees(this.registry.client(chainId), this.registry.get(chainId));
  }

  prepare(chainId: number, request: TxRequest, tier: FeeTierName, gasHint?: bigint): Promise<{ prepared: PreparedTx; quote: FeeQuote }> {
    return prepareTx(this.registry, chainId, request, { tier, gasHint });
  }

  private async record(tx: LocalTx): Promise<void> {
    await this.localTxs.add(tx);
    this.set({ localTxs: [...(await this.localTxs.all())] });
  }

  /** Signs with the local key of `prepared.from` and broadcasts. */
  async submit(prepared: PreparedTx, summary: string, origin: LocalTx["origin"]): Promise<Hash> {
    this.assertCanBroadcast();
    const account = this.state.accounts.find((item) => item.address === prepared.from);
    if (!account || account.kind === "external") throw new WalletError("This account's key is not in the wallet.");
    const hash = await signAndBroadcast(this.registry, prepared, this.vault.signer(account.id));
    await this.record({
      hash,
      chainId: prepared.chainId,
      from: prepared.from,
      to: prepared.to,
      value: prepared.value.toString(),
      data: prepared.data,
      gas: prepared.gas.toString(),
      nonce: prepared.nonce,
      fee: serializeFee(prepared.fee),
      summary,
      origin,
      submittedAt: Date.now(),
      status: "pending",
    });
    notify(`Submitted: ${summary}`);
    return hash;
  }

  /** Sends from an external (MetaMask) account: that wallet shows its own confirmation and signs. */
  async submitExternal(chainId: number, request: TxRequest, summary: string): Promise<Hash> {
    this.assertCanBroadcast();
    const account = this.state.accounts.find((item) => item.address === request.from && item.kind === "external");
    if (!account) throw new WalletError("External account not found.");
    const wallet = await this.findInjected(account.rdns);
    const hash = await sendWithInjected(wallet, this.registry.get(chainId), request);
    const nonce = await this.registry.client(chainId).getTransactionCount({ address: request.from, blockTag: "pending" }).then((count) => Math.max(0, count - 1))
      // Unknown nonce: never infer "replaced" for this transaction, only confirm it from its receipt.
      .catch(() => Number.MAX_SAFE_INTEGER);
    await this.record({
      hash, chainId, from: request.from, to: request.to, value: request.value.toString(), data: request.data, gas: "0", nonce,
      fee: { type: "external" }, summary, origin: "external", submittedAt: Date.now(), status: "pending",
    });
    notify(`Submitted from ${wallet.name}: ${summary}`);
    return hash;
  }

  /** Replaces a pending transaction with a higher fee, or with a zero-value self-send to cancel it. */
  async replace(tx: LocalTx, mode: "speed-up" | "cancel"): Promise<Hash> {
    const previousFee = deserializeFee(tx.fee);
    if (!previousFee) throw new WalletError("This transaction was sent from an external wallet. Speed it up or cancel it there.");
    const market = (await this.quote(tx.chainId)).tiers.fast;
    const fee = bumpFee(previousFee, market);
    const request: TxRequest = mode === "cancel" ? { from: tx.from, to: tx.from, value: 0n } : { from: tx.from, to: tx.to, value: BigInt(tx.value), data: tx.data };
    const { prepared } = await prepareTx(this.registry, tx.chainId, request, { tier: "fast", nonce: tx.nonce, fee });
    const hash = await this.submit(prepared, mode === "cancel" ? `Cancel: ${tx.summary}` : tx.summary, mode);
    await this.localTxs.update(tx.hash, { replacedBy: hash });
    this.set({ localTxs: [...(await this.localTxs.all())] });
    return hash;
  }

  // --- external wallets (MetaMask) -------------------------------------

  async discoverWallets(): Promise<InjectedWallet[]> {
    const wallets = await discoverInjectedWallets();
    this.injected.clear();
    for (const wallet of wallets) this.injected.set(wallet.rdns, wallet);
    return wallets;
  }

  private async findInjected(rdns: string | undefined): Promise<InjectedWallet> {
    let wallet = rdns ? this.injected.get(rdns) : undefined;
    if (!wallet) {
      await this.discoverWallets();
      wallet = rdns ? this.injected.get(rdns) : undefined;
    }
    if (!wallet) throw new WalletError("The browser wallet for this account is not available. Enable its extension and reload the page.");
    return wallet;
  }

  async connectInjected(rdns: string): Promise<number> {
    const wallet = await this.findInjected(rdns);
    const addresses = await requestAccounts(wallet);
    if (addresses.length === 0) throw new WalletError(`${wallet.name} did not share any accounts.`);
    let added = 0;
    for (const address of addresses) {
      const before = this.vault.accounts().length;
      await this.vault.addExternalAccount(address, `${wallet.name} ${address.slice(0, 6)}`, wallet.rdns);
      if (this.vault.accounts().length > before) added += 1;
    }
    this.syncAccounts();
    return added;
  }

  // --- WalletConnect ----------------------------------------------------

  private localAddresses(): Address[] {
    return this.state.accounts.filter((account) => account.kind !== "external").map((account) => account.address);
  }

  private async startWalletConnect(): Promise<void> {
    if (this.state.wc.status === "unconfigured" || this.state.wc.status === "kyc-required") return;
    if (this.wc?.ready) {
      this.setWc({ status: "ready", sessions: this.wc.sessions() });
      this.showNextDappRequest();
      return;
    }
    this.setWc({ status: "starting", error: undefined });
    try {
      this.wc ??= new WalletConnectService(
        this.config.reownProjectId,
        this.config.appName,
        `aw-${this.config.vaultNamespace.slice(0, 12)}`,
        this.registry.list().map((chain) => chain.id),
        {
          onProposal: (proposal) => this.setWc({ proposal }),
          onRequest: (request) => void this.onDappRequest(request),
          onSessionsChanged: (sessions) => this.setWc({ sessions }),
          onExpired: (kind, id) => {
            if (kind === "proposal" && this.state.wc.proposal?.id === id) this.setWc({ proposal: null });
            if (kind === "request") {
              this.dappQueue = this.dappQueue.filter((item) => item.request.id !== id);
              if (this.state.wc.request?.request.id === id) {
                this.setWc({ request: null });
                notify("A WalletConnect request expired.", "error");
                this.showNextDappRequest();
              }
            }
          },
        },
      );
      await this.wc.init();
      this.setWc({ status: "ready" });
    } catch (error) {
      this.setWc({ status: "error", error: describeError(error) });
    }
  }

  private showNextDappRequest(): void {
    if (this.state.phase !== "unlocked" || this.state.wc.request) return;
    const next = this.dappQueue.shift();
    if (next) this.setWc({ request: next });
  }

  private async onDappRequest(request: WcRequest): Promise<void> {
    if (!this.wc) return;
    const parsed = parseRequest(request.chain, request.method, request.params, this.localAddresses());
    try {
      if (parsed.kind === "invalid") {
        await this.wc.respondError(request, parsed.error);
        notify(`${request.peer.name}: request declined — ${parsed.error.message}`, "error");
        return;
      }
      if (parsed.kind === "switch-chain") {
        if (this.registry.has(parsed.chainId)) await this.wc.respond(request, null);
        else await this.wc.respondError(request, RPC_ERRORS.unsupportedChain);
        return;
      }
      if (!this.registry.has(parsed.chainId)) {
        await this.wc.respondError(request, RPC_ERRORS.unsupportedChain);
        return;
      }
    } catch {
      return;
    }
    this.dappQueue.push({ request, parsed });
    this.showNextDappRequest();
  }

  async pairWalletConnect(uri: string): Promise<void> {
    if (this.state.wc.status === "unconfigured") throw new WalletError("WalletConnect is not configured on this server.");
    if (this.state.wc.status === "kyc-required") throw new WalletError("Complete identity verification (KYC) before connecting apps.", "kyc_required");
    if (!this.wc?.ready) await this.startWalletConnect();
    if (!this.wc?.ready) throw new WalletError(this.state.wc.error ?? "WalletConnect could not start.");
    await this.wc.pair(uri);
  }

  async approveProposal(): Promise<void> {
    const proposal = this.state.wc.proposal;
    const account = this.activeAccount;
    if (!proposal || !this.wc) return;
    if (!account || account.kind === "external") throw new WalletError("Switch to an account whose key is in this wallet before connecting an app.");
    await this.wc.approve(proposal, account.address);
    this.setWc({ proposal: null });
    notify(`Connected to ${proposal.peer.name}.`);
  }

  async rejectProposal(): Promise<void> {
    const proposal = this.state.wc.proposal;
    if (!proposal || !this.wc) return;
    this.setWc({ proposal: null });
    await this.wc.reject(proposal).catch(() => undefined);
  }

  /** Completes the visible dApp request. For transactions, `prepared` is the reviewed transaction. */
  async approveDappRequest(prepared?: PreparedTx): Promise<void> {
    const pending = this.state.wc.request;
    if (!pending || !this.wc) return;
    const { request, parsed } = pending;
    try {
      let result: Hex;
      if (parsed.kind === "send-transaction") {
        if (!prepared || prepared.from !== parsed.from || prepared.chainId !== parsed.chainId) throw new WalletError("The reviewed transaction does not match the request.");
        result = await this.submit(prepared, `${request.peer.name} transaction`, "walletconnect");
      } else {
        const account = this.state.accounts.find((item) => item.address === parsed.address && item.kind !== "external");
        if (!account) throw new WalletError(RPC_ERRORS.unauthorized.message);
        const signer = this.vault.signer(account.id);
        result =
          parsed.kind === "personal-sign"
            ? await signer.signMessage({ message: { raw: parsed.messageHex } })
            : await signer.signTypedData(parsed.typedData as Parameters<typeof signer.signTypedData>[0]);
      }
      await this.wc.respond(request, result);
    } catch (error) {
      await this.wc.respondError(request, { code: RPC_ERRORS.internal.code, message: describeError(error).slice(0, 200) }).catch(() => undefined);
      throw error;
    } finally {
      this.setWc({ request: null });
      this.showNextDappRequest();
    }
  }

  async rejectDappRequest(): Promise<void> {
    const pending = this.state.wc.request;
    if (!pending || !this.wc) return;
    this.setWc({ request: null });
    await this.wc.respondError(pending.request, RPC_ERRORS.userRejected).catch(() => undefined);
    this.showNextDappRequest();
  }

  async disconnectSession(topic: string): Promise<void> {
    await this.wc?.disconnect(topic);
  }

  // --- security settings ------------------------------------------------

  async enableBiometrics(): Promise<void> {
    const enrollment = await enrollPasskey(this.config.appName);
    await this.vault.enablePasskey(enrollment);
    this.set({ passkeyEnabled: true });
  }

  async disableBiometrics(): Promise<void> {
    await this.vault.disablePasskey();
    this.set({ passkeyEnabled: false });
  }

  async changePassword(current: string, next: string): Promise<void> {
    await this.vault.changePassword(current, next);
  }

  /** Deletes the vault and all wallet data from this browser. Funds remain on-chain, recoverable only with the phrase or keys. */
  async removeWallet(password: string): Promise<void> {
    await this.vault.verifyPassword(password);
    await this.wc?.disconnectAll();
    this.stopSync();
    this.vault.lock();
    this.localTxs.forget();
    await this.db.destroy();
    window.location.reload();
  }

  /** For a forgotten password: deletes the vault without unlocking it. Only the recovery phrase can restore the accounts. */
  async forgetWallet(): Promise<void> {
    this.stopSync();
    this.vault.lock();
    this.localTxs.forget();
    await this.db.destroy();
    window.location.reload();
  }

  validateRecipient(input: string): Address {
    const text = input.trim();
    if (!isAddress(text, { strict: false })) throw new WalletError("Enter a valid address: 0x followed by 40 hexadecimal characters.");
    if (text !== text.toLowerCase() && text !== `0x${text.slice(2).toUpperCase()}` && !isAddress(text, { strict: true })) {
      throw new WalletError("This address fails its checksum, so a character was probably mistyped. Copy it again from the recipient.");
    }
    const address = getAddress(text);
    if (address === "0x0000000000000000000000000000000000000000") throw new WalletError("Sending to the zero address would destroy the funds.");
    return address;
  }
}
