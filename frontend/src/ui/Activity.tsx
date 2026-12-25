import { useMemo, useState } from "react";

import { formatTimestamp, shortAddress } from "../lib/format";
import type { HistoryEntry } from "../tx/history";
import type { LocalTx } from "../tx/local";
import { useAppState, useAsyncAction, useController } from "./hooks";
import { ErrorText, Notice, Spinner } from "./primitives";

function PendingRow({ tx }: { tx: LocalTx }) {
  const controller = useController();
  const action = useAsyncAction();
  const [confirm, setConfirm] = useState<"speed-up" | "cancel" | null>(null);
  const canReplace = tx.status === "pending" && tx.fee.type !== "external" && !tx.replacedBy;
  const label = { pending: tx.replacedBy ? "Replacing" : "Pending", confirmed: "Confirmed", failed: "Failed", dropped: "Replaced" }[tx.status];
  return (
    <li className={`w3-activity w3-activity-${tx.status}`}>
      <span className={`status ${tx.status === "failed" ? "w3-status-danger" : tx.status === "confirmed" ? "status-ready" : "status-pending"}`}>{label}</span>
      <span className="w3-activity-main">
        <strong>{tx.summary}</strong>
        <small>
          {formatTimestamp(tx.submittedAt)} · nonce {tx.nonce} ·{" "}
          <a href={controller.registry.explorerTx(tx.chainId, tx.hash)} target="_blank" rel="noopener noreferrer">{shortAddress(tx.hash, 6)}</a>
        </small>
        <ErrorText message={action.error} />
      </span>
      {canReplace && (
        <span className="w3-activity-actions">
          {confirm ? (
            <>
              <button type="button" className="w3-small" disabled={action.busy} onClick={() => void action.run(async () => { await controller.replace(tx, confirm); setConfirm(null); })}>
                {action.busy ? <Spinner label="Signing…" /> : confirm === "cancel" ? "Confirm cancel (pays a fee)" : "Confirm higher fee"}
              </button>
              <button type="button" className="button-secondary w3-small" disabled={action.busy} onClick={() => setConfirm(null)}>Keep waiting</button>
            </>
          ) : (
            <>
              <button type="button" className="button-secondary w3-small" onClick={() => setConfirm("speed-up")}>Speed up</button>
              <button type="button" className="button-secondary w3-small" onClick={() => setConfirm("cancel")}>Cancel</button>
            </>
          )}
        </span>
      )}
    </li>
  );
}

function HistoryRow({ entry }: { entry: HistoryEntry }) {
  const controller = useController();
  const counterparty = entry.direction === "in" ? entry.from : entry.to;
  return (
    <li className="w3-activity">
      <span className={`status ${entry.direction === "in" ? "status-ready" : ""}`}>{entry.direction === "in" ? "Received" : entry.direction === "out" ? "Sent" : "Self"}</span>
      <span className="w3-activity-main">
        <strong>
          {entry.direction === "in" ? "+" : entry.direction === "out" ? "−" : ""}{entry.amount} {entry.asset}
          {entry.unverifiedToken && <span className="status w3-status-warning w3-inline-status">Unverified token</span>}
        </strong>
        <small>
          {entry.direction === "in" ? "from" : "to"} {counterparty ? shortAddress(counterparty) : "contract creation"} ·{" "}
          {entry.timestamp ? formatTimestamp(entry.timestamp) : `block ${entry.blockNumber.toLocaleString()}`} ·{" "}
          <a href={controller.registry.explorerTx(entry.chainId, entry.hash)} target="_blank" rel="noopener noreferrer">{shortAddress(entry.hash, 6)}</a>
        </small>
      </span>
    </li>
  );
}

export function Activity() {
  const controller = useController();
  const state = useAppState();
  const [showSuspicious, setShowSuspicious] = useState(false);
  const account = controller.activeAccount;
  const chain = controller.registry.get(state.chainId);

  const { local, entries, hiddenCount } = useMemo(() => {
    const confirmed = state.history.data ?? [];
    const indexed = new Set(confirmed.map((entry) => entry.hash));
    const mine = state.localTxs.filter((tx) => tx.chainId === state.chainId && tx.from === account?.address && !(tx.status === "confirmed" && indexed.has(tx.hash)));
    // Address-poisoning and airdrop spam: zero-value transfers and incoming tokens the user never added.
    const suspicious = (entry: HistoryEntry) => entry.zeroValue || (entry.direction === "in" && entry.unverifiedToken);
    return {
      local: mine,
      entries: showSuspicious ? confirmed : confirmed.filter((entry) => !suspicious(entry)),
      hiddenCount: confirmed.filter(suspicious).length,
    };
  }, [state.history.data, state.localTxs, state.chainId, account?.address, showSuspicious]);

  if (!account) return null;
  return (
    <>
      {local.length > 0 && <ul className="w3-activity-list" aria-label="Transactions sent from this wallet">{local.map((tx) => <PendingRow key={tx.hash} tx={tx} />)}</ul>}
      {state.history.status === "loading" && !state.history.data && <Spinner label={`Loading history from ${chain.name}…`} />}
      {state.history.status === "error" && <Notice tone="warning">{state.history.error}</Notice>}
      {state.history.status === "ready" && entries.length === 0 && local.length === 0 && <p className="muted">No transactions on {chain.name} for this account yet.</p>}
      {entries.length > 0 && <ul className="w3-activity-list" aria-label="Confirmed transfers">{entries.map((entry) => <HistoryRow key={entry.id} entry={entry} />)}</ul>}
      <div className="w3-actions w3-activity-footer">
        {hiddenCount > 0 && (
          <button type="button" className="w3-link" onClick={() => setShowSuspicious((current) => !current)}>
            {showSuspicious ? "Hide" : "Show"} {hiddenCount} suspicious transfer{hiddenCount === 1 ? "" : "s"} (zero-value or unverified tokens)
          </button>
        )}
        <a href={controller.registry.explorerAddress(state.chainId, account.address)} target="_blank" rel="noopener noreferrer">Full history on the block explorer ↗</a>
      </div>
      {showSuspicious && hiddenCount > 0 && <Notice tone="warning">Never copy an address from these entries. Scammers send worthless transfers from look-alike addresses hoping you will paste theirs later.</Notice>}
    </>
  );
}

