import { useEffect, useState } from "react";

import type { ScanResult } from "../scan/parse";
import { Activity } from "./Activity";
import { Connections } from "./Connections";
import { DappDialogs } from "./DappDialogs";
import { useAppState, useController } from "./hooks";
import { Onboarding } from "./Onboarding";
import { Portfolio } from "./Portfolio";
import { AddressText, CopyButton, Notice, Spinner } from "./primitives";
import { ReceiveDialog } from "./Receive";
import { ScanDialog } from "./Scan";
import { SendDialog } from "./Send";
import { Settings } from "./Settings";
import { Unlock } from "./Unlock";

type Tab = "assets" | "activity" | "connections" | "settings";
const TABS: Array<{ id: Tab; label: string }> = [
  { id: "assets", label: "Assets" },
  { id: "activity", label: "Activity" },
  { id: "connections", label: "Connections" },
  { id: "settings", label: "Settings" },
];

function SyncStatus() {
  const state = useAppState();
  const [, setTick] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setTick((value) => value + 1), 5000);
    return () => window.clearInterval(timer);
  }, []);
  if (state.syncError) return <span className="w3-sync w3-sync-error" role="status"><span aria-hidden="true">●</span> Not syncing: {state.syncError}</span>;
  if (state.blockNumber === null || state.lastSyncAt === null) return <span className="w3-sync" role="status"><span aria-hidden="true">●</span> Connecting to the network…</span>;
  const seconds = Math.max(0, Math.round((Date.now() - state.lastSyncAt) / 1000));
  return (
    <span className={`w3-sync ${seconds > 60 ? "w3-sync-stale" : "w3-sync-live"}`} role="status">
      <span aria-hidden="true">●</span> Block {state.blockNumber.toLocaleString()} · {seconds < 5 ? "just now" : `${seconds}s ago`}
    </span>
  );
}

function Wallet() {
  const controller = useController();
  const state = useAppState();
  const [tab, setTab] = useState<Tab>("assets");
  const [dialog, setDialog] = useState<"send" | "receive" | "scan" | null>(null);
  const [scanned, setScanned] = useState<Extract<ScanResult, { type: "address" | "payment" }> | undefined>();
  const account = controller.activeAccount;
  const chains = controller.registry.list().filter((chain) => state.showTestnets || !chain.testnet || chain.id === state.chainId);
  const chain = controller.registry.get(state.chainId);
  const pendingCount = state.localTxs.filter((tx) => tx.status === "pending" && tx.chainId === state.chainId && tx.from === account?.address).length;

  if (!account) return <Notice tone="danger">This wallet has no accounts. Lock it and import your recovery phrase again.</Notice>;

  return (
    <>
      <header className="page-header w3-header">
        <div>
          <p className="eyebrow">Web3 wallet · non-custodial</p>
          <h1>{account.name}</h1>
          <p className="w3-address-line">
            <AddressText address={account.address} full /> <CopyButton value={account.address} />
            {account.kind === "external" && <span className="status w3-inline-status">Signs in extension wallet</span>}
          </p>
        </div>
        <div className="w3-controls">
          <label>
            <span>Account</span>
            <select data-native value={account.id} onChange={(event) => void controller.setActiveAccount(event.target.value)}>
              {state.accounts.map((item) => <option key={item.id} value={item.id}>{item.name} ({item.address.slice(0, 6)}…{item.address.slice(-4)})</option>)}
            </select>
          </label>
          <label>
            <span>Network</span>
            <select data-native value={state.chainId} onChange={(event) => void controller.setChain(Number(event.target.value))}>
              {chains.map((item) => <option key={item.id} value={item.id}>{item.name}{item.testnet ? " (testnet)" : ""}</option>)}
            </select>
          </label>
          <button type="button" className="button-secondary" onClick={controller.lock}>Lock</button>
        </div>
      </header>

      {!controller.config.canBroadcast && (
        <Notice tone="warning">
          <strong>View-only.</strong> You can create a wallet, receive funds and see balances. Sending and connecting apps unlock after identity verification. <a href={controller.config.kycUrl}>Complete KYC</a>
        </Notice>
      )}
      {chain.testnet && <Notice>You are on a test network. Coins here have no value.</Notice>}

      <div className="w3-toolbar">
        <div className="w3-actions">
          <button type="button" onClick={() => { setScanned(undefined); setDialog("send"); }}>Send</button>
          <button type="button" className="button-secondary" onClick={() => setDialog("receive")}>Receive</button>
          <button type="button" className="button-secondary" onClick={() => setDialog("scan")}>Scan QR</button>
          <button type="button" className="button-secondary" onClick={() => void controller.refresh({ force: true })}>Refresh</button>
        </div>
        <SyncStatus />
      </div>

      <div className="w3-tabs" role="tablist" aria-label="Wallet sections">
        {TABS.map((item) => (
          <button key={item.id} type="button" role="tab" id={`w3-tab-${item.id}`} aria-selected={tab === item.id} aria-controls={`w3-panel-${item.id}`} className={tab === item.id ? "is-active" : ""} onClick={() => setTab(item.id)}>
            {item.label}
            {item.id === "activity" && pendingCount > 0 && <span className="w3-badge">{pendingCount}</span>}
            {item.id === "connections" && state.wc.sessions.length > 0 && <span className="w3-badge">{state.wc.sessions.length}</span>}
          </button>
        ))}
      </div>

      <div role="tabpanel" id={`w3-panel-${tab}`} aria-labelledby={`w3-tab-${tab}`}>
        {tab === "assets" && <section className="panel"><h2>Balances on {chain.name}</h2><Portfolio /></section>}
        {tab === "activity" && <section className="panel"><h2>Activity on {chain.name}</h2><Activity /></section>}
        {tab === "connections" && <Connections />}
        {tab === "settings" && <Settings />}
      </div>

      {dialog === "send" && <SendDialog initial={scanned} onClose={() => setDialog(null)} />}
      {dialog === "receive" && <ReceiveDialog onClose={() => setDialog(null)} />}
      {dialog === "scan" && (
        <ScanDialog
          title="Scan a QR code"
          accept={["address", "payment", "walletconnect"]}
          onClose={() => setDialog(null)}
          onResult={(result) => {
            if (result.type === "walletconnect") {
              setDialog(null);
              setTab("connections");
              controller.pairWalletConnect(result.uri).catch((error: unknown) => {
                const toast = (window as unknown as { showToast?: (message: string, type?: string) => void }).showToast;
                toast?.(error instanceof Error ? error.message : "Could not connect to the app.", "error");
              });
            } else if (result.type === "address" || result.type === "payment") {
              setScanned(result);
              setDialog("send");
            }
          }}
        />
      )}
      <DappDialogs />
    </>
  );
}

export function App() {
  const state = useAppState();
  switch (state.phase) {
    case "loading":
      return <Spinner label="Opening wallet…" />;
    case "fatal":
      return <Notice tone="danger"><strong>The wallet could not start.</strong> {state.fatal}</Notice>;
    case "onboarding":
      return <Onboarding />;
    case "locked":
      return <Unlock />;
    case "unlocked":
      return <Wallet />;
  }
}
