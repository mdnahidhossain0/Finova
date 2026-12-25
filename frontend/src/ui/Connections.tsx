import { type FormEvent, useEffect, useState } from "react";

import type { InjectedWallet } from "../external/injected";
import { formatTimestamp } from "../lib/format";
import { parseScanned } from "../scan/parse";
import { useAppState, useAsyncAction, useController } from "./hooks";
import { AddressText, ErrorText, Notice, Spinner } from "./primitives";
import { ScanDialog } from "./Scan";

function WalletConnectPanel() {
  const controller = useController();
  const state = useAppState();
  const action = useAsyncAction();
  const [uri, setUri] = useState("");
  const [scanning, setScanning] = useState(false);
  const { wc } = state;

  const pair = (text: string) =>
    action.run(async () => {
      const parsed = parseScanned(text);
      if (parsed.type !== "walletconnect") throw new Error(parsed.type === "unknown" ? parsed.reason : "That is an address, not a WalletConnect code.");
      await controller.pairWalletConnect(parsed.uri);
      setUri("");
    });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void pair(uri);
  };

  return (
    <section className="panel">
      <p className="eyebrow">WalletConnect</p>
      <h2>Connect to an app</h2>
      {wc.status === "unconfigured" && <Notice tone="warning">WalletConnect is not configured on this server (REOWN_PROJECT_ID is missing), so apps cannot connect yet.</Notice>}
      {wc.status === "kyc-required" && <Notice tone="warning">Connecting apps is available after identity verification. <a href={controller.config.kycUrl}>Complete KYC</a>.</Notice>}
      {wc.status === "error" && <Notice tone="danger">WalletConnect could not start: {wc.error}</Notice>}
      {wc.status === "starting" && <Spinner label="Connecting to the WalletConnect relay…" />}
      {(wc.status === "ready" || wc.status === "off" || wc.status === "error") && (
        <>
          <p className="muted">In the app, choose “WalletConnect”, then scan its QR code or copy the code and paste it here. You approve every connection and every signature.</p>
          <form onSubmit={submit} className="w3-form" method="get">
            <label htmlFor="w3-wc-uri">WalletConnect code</label>
            <div className="w3-inline">
              <input id="w3-wc-uri" value={uri} onChange={(event) => setUri(event.target.value)} placeholder="wc:…" autoComplete="off" spellCheck={false} />
              <button type="button" className="button-secondary" onClick={() => setScanning(true)}>Scan</button>
              <button type="submit" disabled={action.busy || !uri.trim()}>{action.busy ? <Spinner label="Pairing…" /> : "Connect"}</button>
            </div>
            <ErrorText message={action.error} />
          </form>
        </>
      )}
      <h3>Connected apps</h3>
      {wc.sessions.length === 0 ? <p className="muted">No apps are connected.</p> : (
        <ul className="w3-sessions">
          {wc.sessions.map((session) => (
            <li key={session.topic}>
              <span>
                <strong>{session.peer.name}</strong>
                <small>{session.peer.url || "no website given"} · {session.accounts.map((address) => <AddressText key={address} address={address} />)} · expires {formatTimestamp(session.expiresAt)}</small>
              </span>
              <button type="button" className="button-secondary w3-small" onClick={() => void action.run(() => controller.disconnectSession(session.topic))}>Disconnect</button>
            </li>
          ))}
        </ul>
      )}
      {scanning && <ScanDialog title="Scan WalletConnect code" accept={["walletconnect"]} onClose={() => setScanning(false)} onResult={(result) => { setScanning(false); if (result.type === "walletconnect") void pair(result.uri); }} />}
    </section>
  );
}

function BrowserWalletPanel() {
  const controller = useController();
  const state = useAppState();
  const action = useAsyncAction();
  const [wallets, setWallets] = useState<InjectedWallet[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void controller.discoverWallets().then((found) => !cancelled && setWallets(found));
    return () => {
      cancelled = true;
    };
  }, [controller]);

  const external = state.accounts.filter((account) => account.kind === "external");
  return (
    <section className="panel">
      <p className="eyebrow">MetaMask and browser wallets</p>
      <h2>Use an extension wallet</h2>
      <p className="muted">Connect MetaMask (or another EIP-6963 wallet) to see its accounts here and send from them. Its keys stay in the extension, which confirms and signs each transaction.</p>
      <p className="muted">To move a MetaMask wallet into this one instead, import its recovery phrase: both use the same derivation path, so the addresses match.</p>
      {wallets === null && <Spinner label="Looking for browser wallets…" />}
      {wallets?.length === 0 && <Notice>No wallet extension was detected in this browser.</Notice>}
      {wallets && wallets.length > 0 && (
        <ul className="w3-sessions">
          {wallets.map((wallet) => (
            <li key={wallet.rdns}>
              <span className="w3-wallet-name">
                {wallet.icon && <img src={wallet.icon} alt="" width={24} height={24} />}
                <strong>{wallet.name}</strong>
              </span>
              <button
                type="button"
                className="button-secondary w3-small"
                disabled={action.busy}
                onClick={() => void action.run(async () => {
                  const added = await controller.connectInjected(wallet.rdns);
                  setMessage(added > 0 ? `Added ${added} account${added === 1 ? "" : "s"} from ${wallet.name}.` : `Those ${wallet.name} accounts are already in your list.`);
                })}
              >
                {action.busy ? "Waiting…" : "Connect"}
              </button>
            </li>
          ))}
        </ul>
      )}
      <ErrorText message={action.error} />
      {message && <Notice tone="success">{message}</Notice>}
      {external.length > 0 && (
        <>
          <h3>External accounts</h3>
          <ul className="w3-sessions">
            {external.map((account) => (
              <li key={account.id}>
                <span><strong>{account.name}</strong><small><AddressText address={account.address} full /></small></span>
                <button type="button" className="button-secondary w3-small" onClick={() => void action.run(() => controller.removeAccount(account.id))}>Remove</button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

export function Connections() {
  return (
    <div className="w3-grid">
      <WalletConnectPanel />
      <BrowserWalletPanel />
    </div>
  );
}
