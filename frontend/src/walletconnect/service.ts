import type { Address } from "viem";

import { WalletError } from "../lib/errors";
import { SUPPORTED_EVENTS, SUPPORTED_METHODS, parseCaipChain } from "./requests";

export interface PeerInfo {
  name: string;
  url: string;
  description: string;
}

export interface VerifyInfo {
  /** VALID: the request came from the domain it claims. INVALID: domain mismatch. UNKNOWN: could not be verified. */
  validation: "VALID" | "INVALID" | "UNKNOWN";
  isScam: boolean;
  origin: string;
}

export interface WcSession {
  topic: string;
  peer: PeerInfo;
  accounts: Address[];
  chains: number[];
  expiresAt: number;
}

export interface WcProposal {
  id: number;
  peer: PeerInfo;
  verify: VerifyInfo;
  requestedChains: number[];
  /** Required chains or namespaces this wallet cannot serve; non-empty means it cannot be approved. */
  unsupported: string[];
  expiresAt: number;
  raw: unknown;
}

export interface WcRequest {
  id: number;
  topic: string;
  chain: string;
  method: string;
  params: unknown;
  peer: PeerInfo;
  verify: VerifyInfo;
}

export interface WcCallbacks {
  onProposal: (proposal: WcProposal) => void;
  onRequest: (request: WcRequest) => void;
  onSessionsChanged: (sessions: WcSession[]) => void;
  onExpired: (kind: "proposal" | "request", id: number) => void;
}

interface Metadata {
  name?: string;
  url?: string;
  description?: string;
}

function clean(text: string | undefined, max: number): string {
  return (text ?? "").replace(/[\u0000-\u001f\u007f-\u009f​-‏‪-‮⁦-⁩]/g, "").trim().slice(0, max);
}

function peerInfo(metadata: Metadata | undefined): PeerInfo {
  return { name: clean(metadata?.name, 60) || "Unknown app", url: clean(metadata?.url, 200), description: clean(metadata?.description, 200) };
}

function verifyInfo(context: { verified?: { validation?: string; isScam?: boolean; origin?: string } } | undefined): VerifyInfo {
  const validation = context?.verified?.validation;
  return {
    validation: validation === "VALID" || validation === "INVALID" ? validation : "UNKNOWN",
    isScam: context?.verified?.isScam === true,
    origin: clean(context?.verified?.origin, 200),
  };
}

type Namespaces = Record<string, { chains?: string[]; accounts?: string[]; methods?: string[]; events?: string[] }>;

interface SessionStruct {
  topic: string;
  expiry: number;
  namespaces: Namespaces;
  peer: { metadata: Metadata };
}

interface WalletKitLike {
  pair(args: { uri: string }): Promise<void>;
  approveSession(args: { id: number; namespaces: unknown }): Promise<unknown>;
  rejectSession(args: { id: number; reason: unknown }): Promise<void>;
  respondSessionRequest(args: { topic: string; response: unknown }): Promise<void>;
  disconnectSession(args: { topic: string; reason: unknown }): Promise<void>;
  getActiveSessions(): Record<string, SessionStruct>;
  on(event: string, listener: (args: never) => void): unknown;
}

interface UtilsLike {
  buildApprovedNamespaces(args: { proposal: unknown; supportedNamespaces: unknown }): unknown;
  getSdkError(key: string): unknown;
}

/** Wallet-side WalletConnect: dApps connect to this wallet and send signing requests. */
export class WalletConnectService {
  private kit: WalletKitLike | null = null;
  private utils: UtilsLike | null = null;

  constructor(
    private readonly projectId: string,
    private readonly appName: string,
    private readonly storagePrefix: string,
    private readonly supportedChains: number[],
    private readonly callbacks: WcCallbacks,
  ) {}

  get ready(): boolean {
    return this.kit !== null;
  }

  async init(): Promise<void> {
    if (this.kit) return;
    if (!this.projectId) throw new WalletError("WalletConnect is not configured on this server.", "walletconnect_unconfigured");
    // Loaded on demand so the SDK is not part of the initial bundle.
    const [{ Core }, { WalletKit }, utils] = await Promise.all([import("@walletconnect/core"), import("@reown/walletkit"), import("@walletconnect/utils")]);
    const core = new Core({ projectId: this.projectId, customStoragePrefix: this.storagePrefix, telemetryEnabled: false });
    const kit = (await WalletKit.init({
      core,
      metadata: {
        name: `${this.appName} Web3 Wallet`,
        description: "Non-custodial wallet. Keys stay in the browser.",
        url: window.location.origin,
        icons: [],
      },
    })) as unknown as WalletKitLike;
    this.utils = utils as unknown as UtilsLike;

    kit.on("session_proposal", ((event: { id: number; params: Record<string, unknown>; verifyContext?: never }) => {
      this.callbacks.onProposal(this.describeProposal(event));
    }) as never);
    kit.on("session_request", ((event: { id: number; topic: string; params: { chainId: string; request: { method: string; params: unknown } }; verifyContext?: never }) => {
      const session = kit.getActiveSessions()[event.topic];
      this.callbacks.onRequest({
        id: event.id,
        topic: event.topic,
        chain: event.params.chainId,
        method: event.params.request.method,
        params: event.params.request.params,
        peer: peerInfo(session?.peer.metadata),
        verify: verifyInfo(event.verifyContext),
      });
    }) as never);
    kit.on("session_delete", (() => this.callbacks.onSessionsChanged(this.sessions())) as never);
    kit.on("proposal_expire", ((event: { id: number }) => this.callbacks.onExpired("proposal", event.id)) as never);
    kit.on("session_request_expire", ((event: { id: number }) => this.callbacks.onExpired("request", event.id)) as never);

    this.kit = kit;
    this.callbacks.onSessionsChanged(this.sessions());
  }

  private describeProposal(event: { id: number; params: Record<string, unknown> }): WcProposal {
    const params = event.params as {
      proposer?: { metadata?: Metadata };
      requiredNamespaces?: Namespaces;
      optionalNamespaces?: Namespaces;
      expiryTimestamp?: number;
    };
    const required = params.requiredNamespaces ?? {};
    const optional = params.optionalNamespaces ?? {};
    const chainsOf = (namespaces: Namespaces) =>
      Object.entries(namespaces).flatMap(([key, value]) => (key.includes(":") ? [key] : (value.chains ?? [])));
    const unsupported = new Set<string>();
    for (const [key, value] of Object.entries(required)) {
      if (!key.startsWith("eip155")) unsupported.add(key);
      for (const method of value.methods ?? []) if (!SUPPORTED_METHODS.includes(method)) unsupported.add(method);
    }
    const requested = new Set<number>();
    for (const caip of chainsOf(required)) {
      const id = parseCaipChain(caip);
      if (id === null || !this.supportedChains.includes(id)) unsupported.add(caip);
      else requested.add(id);
    }
    for (const caip of chainsOf(optional)) {
      const id = parseCaipChain(caip);
      if (id !== null && this.supportedChains.includes(id)) requested.add(id);
    }
    return {
      id: event.id,
      peer: peerInfo(params.proposer?.metadata),
      verify: verifyInfo((event as { verifyContext?: never }).verifyContext),
      requestedChains: [...requested],
      unsupported: [...unsupported],
      expiresAt: (params.expiryTimestamp ?? 0) * 1000,
      raw: event.params,
    };
  }

  private require(): { kit: WalletKitLike; utils: UtilsLike } {
    if (!this.kit || !this.utils) throw new WalletError("WalletConnect is still starting. Try again in a moment.");
    return { kit: this.kit, utils: this.utils };
  }

  async pair(uri: string): Promise<void> {
    await this.require().kit.pair({ uri });
  }

  async approve(proposal: WcProposal, address: Address): Promise<void> {
    const { kit, utils } = this.require();
    const chains = this.supportedChains.map((id) => `eip155:${id}`);
    const namespaces = utils.buildApprovedNamespaces({
      proposal: proposal.raw,
      supportedNamespaces: {
        eip155: { chains, methods: SUPPORTED_METHODS, events: SUPPORTED_EVENTS, accounts: chains.map((chain) => `${chain}:${address}`) },
      },
    });
    await kit.approveSession({ id: proposal.id, namespaces });
    this.callbacks.onSessionsChanged(this.sessions());
  }

  async reject(proposal: WcProposal): Promise<void> {
    const { kit, utils } = this.require();
    await kit.rejectSession({ id: proposal.id, reason: utils.getSdkError("USER_REJECTED") });
  }

  async respond(request: Pick<WcRequest, "id" | "topic">, result: unknown): Promise<void> {
    await this.require().kit.respondSessionRequest({ topic: request.topic, response: { id: request.id, jsonrpc: "2.0", result } });
  }

  async respondError(request: Pick<WcRequest, "id" | "topic">, error: { code: number; message: string }): Promise<void> {
    await this.require().kit.respondSessionRequest({ topic: request.topic, response: { id: request.id, jsonrpc: "2.0", error } });
  }

  sessions(): WcSession[] {
    if (!this.kit) return [];
    return Object.values(this.kit.getActiveSessions()).map((session) => {
      const accounts = Object.values(session.namespaces).flatMap((namespace) => namespace.accounts ?? []);
      return {
        topic: session.topic,
        peer: peerInfo(session.peer.metadata),
        accounts: [...new Set(accounts.map((account) => account.split(":")[2] as Address))],
        chains: [...new Set(accounts.map((account) => Number(account.split(":")[1])))],
        expiresAt: session.expiry * 1000,
      };
    });
  }

  async disconnect(topic: string): Promise<void> {
    const { kit, utils } = this.require();
    await kit.disconnectSession({ topic, reason: utils.getSdkError("USER_DISCONNECTED") });
    this.callbacks.onSessionsChanged(this.sessions());
  }

  async disconnectAll(): Promise<void> {
    if (!this.kit) return;
    await Promise.allSettled(this.sessions().map((session) => this.disconnect(session.topic)));
  }
}
