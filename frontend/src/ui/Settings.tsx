import { type FormEvent, useEffect, useState } from "react";

import { assessPassword } from "../vault/password";
import type { AccountMeta } from "../vault/record";
import { useAppState, useAsyncAction, useController } from "./hooks";
import { AddressText, CopyButton, ErrorText, Field, Modal, Notice, PasswordInput, Spinner } from "./primitives";

/** Shows a secret after the wallet password is re-entered, and clears it when the dialog closes or after a minute. */
function RevealDialog({ title, warning, load, onClose }: { title: string; warning: string; load: (password: string) => Promise<string>; onClose: () => void }) {
  const action = useAsyncAction();
  const [password, setPassword] = useState("");
  const [secret, setSecret] = useState<string | null>(null);

  useEffect(() => {
    if (!secret) return;
    const timer = window.setTimeout(onClose, 60_000);
    return () => window.clearTimeout(timer);
  }, [secret, onClose]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void action.run(async () => {
      setSecret(await load(password));
      setPassword("");
    });
  };

  return (
    <Modal title={title} onClose={onClose}>
      <Notice tone="danger"><strong>{warning}</strong> Make sure nobody can see your screen, and never type it into a website or send it to anyone.</Notice>
      {secret === null ? (
        <form onSubmit={submit} className="w3-form" method="get">
          <Field label="Wallet password">{(id) => <PasswordInput id={id} value={password} onChange={setPassword} autoComplete="current-password" autoFocus />}</Field>
          <ErrorText message={action.error} />
          <div className="w3-actions">
            <button type="button" className="button-secondary" onClick={onClose}>Cancel</button>
            <button type="submit" disabled={action.busy || !password}>{action.busy ? <Spinner label="Checking…" /> : "Reveal"}</button>
          </div>
        </form>
      ) : (
        <>
          <pre className="w3-message w3-secret">{secret}</pre>
          <p className="muted">This closes automatically after one minute.</p>
          <div className="w3-actions">
            <CopyButton value={secret} label="Copy (clipboard is readable by other apps)" />
            <button type="button" onClick={onClose}>Done</button>
          </div>
        </>
      )}
    </Modal>
  );
}

function ChangePasswordDialog({ onClose }: { onClose: () => void }) {
  const controller = useController();
  const action = useAsyncAction();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const assessment = next ? assessPassword(next) : null;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void action.run(async () => {
      await controller.changePassword(current, next);
      onClose();
    });
  };
  return (
    <Modal title="Change wallet password" onClose={onClose}>
      <form onSubmit={submit} className="w3-form" method="get">
        <Field label="Current password">{(id) => <PasswordInput id={id} value={current} onChange={setCurrent} autoComplete="current-password" autoFocus />}</Field>
        <Field label="New password" hint={assessment ? <span className={assessment.ok ? "w3-ok" : "w3-bad"}>{assessment.message}</span> : undefined}>
          {(id) => <PasswordInput id={id} value={next} onChange={setNext} autoComplete="new-password" />}
        </Field>
        <Field label="Confirm new password" hint={confirm && confirm !== next ? <span className="w3-bad">Passwords do not match.</span> : undefined}>
          {(id) => <PasswordInput id={id} value={confirm} onChange={setConfirm} autoComplete="new-password" />}
        </Field>
        <ErrorText message={action.error} />
        <div className="w3-actions">
          <button type="button" className="button-secondary" onClick={onClose}>Cancel</button>
          <button type="submit" disabled={action.busy || !current || !assessment?.ok || next !== confirm}>{action.busy ? <Spinner label="Re-encrypting…" /> : "Change password"}</button>
        </div>
      </form>
    </Modal>
  );
}

function ImportKeyDialog({ onClose }: { onClose: () => void }) {
  const controller = useController();
  const action = useAsyncAction();
  const [key, setKey] = useState("");
  const [name, setName] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void action.run(async () => {
      await controller.importAccount(key, name);
      setKey("");
      onClose();
    });
  };
  return (
    <Modal title="Import a private key" onClose={onClose}>
      <Notice tone="warning">An imported key is not covered by your recovery phrase. Keep its own backup.</Notice>
      <form onSubmit={submit} className="w3-form" method="get">
        <Field label="Private key (64 hex characters)">
          {(id) => <textarea id={id} className="w3-secret-input" rows={2} value={key} onChange={(event) => setKey(event.target.value)} autoComplete="off" spellCheck={false} data-autofocus="" />}
        </Field>
        <Field label="Account name (optional)">{(id) => <input id={id} value={name} onChange={(event) => setName(event.target.value)} maxLength={40} autoComplete="off" />}</Field>
        <ErrorText message={action.error} />
        <div className="w3-actions">
          <button type="button" className="button-secondary" onClick={onClose}>Cancel</button>
          <button type="submit" disabled={action.busy || !key.trim()}>{action.busy ? <Spinner label="Encrypting…" /> : "Import"}</button>
        </div>
      </form>
    </Modal>
  );
}

function RemoveWalletDialog({ onClose }: { onClose: () => void }) {
  const controller = useController();
  const action = useAsyncAction();
  const [password, setPassword] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void action.run(() => controller.removeWallet(password));
  };
  return (
    <Modal title="Remove wallet from this browser" onClose={onClose}>
      <Notice tone="danger">
        <strong>This permanently deletes the encrypted keys from this browser.</strong> Your funds remain on the blockchain, and only your recovery phrase or private keys can reach them afterwards. Finova cannot restore them.
      </Notice>
      <form onSubmit={submit} className="w3-form" method="get">
        <label className="w3-check">
          <input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />
          <span>I have my recovery phrase (and any imported private keys) backed up.</span>
        </label>
        <Field label="Wallet password">{(id) => <PasswordInput id={id} value={password} onChange={setPassword} autoComplete="current-password" autoFocus />}</Field>
        <ErrorText message={action.error} />
        <div className="w3-actions">
          <button type="button" className="button-secondary" onClick={onClose}>Keep wallet</button>
          <button type="submit" className="button-danger" disabled={action.busy || !confirmed || !password}>{action.busy ? <Spinner label="Removing…" /> : "Remove wallet"}</button>
        </div>
      </form>
    </Modal>
  );
}

function AccountRow({ account, onExport }: { account: AccountMeta; onExport: (account: AccountMeta) => void }) {
  const controller = useController();
  const state = useAppState();
  const action = useAsyncAction();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(account.name);
  const [removing, setRemoving] = useState(false);
  const kind = { hd: `Recovery phrase · #${(account.index ?? 0) + 1}`, key: "Imported key", external: "Extension wallet" }[account.kind];
  return (
    <li>
      <span>
        {editing ? (
          <form className="w3-inline" method="get" onSubmit={(event) => { event.preventDefault(); void action.run(async () => { await controller.renameAccount(account.id, name); setEditing(false); }); }}>
            <input value={name} onChange={(event) => setName(event.target.value)} maxLength={40} aria-label="Account name" data-autofocus="" />
            <button type="submit" className="w3-small" disabled={action.busy}>Save</button>
          </form>
        ) : (
          <strong>{account.name}{account.id === state.activeAccountId && <span className="status status-ready w3-inline-status">Active</span>}</strong>
        )}
        <small><AddressText address={account.address} full /> · {kind}</small>
        <ErrorText message={action.error} />
      </span>
      <span className="w3-row-actions">
        {!editing && <button type="button" className="w3-link" onClick={() => setEditing(true)}>Rename</button>}
        {account.kind !== "external" && <button type="button" className="w3-link" onClick={() => onExport(account)}>Export key</button>}
        {state.accounts.length > 1 && (removing ? (
          <button type="button" className="w3-link w3-danger-link" onClick={() => void action.run(() => controller.removeAccount(account.id))}>
            {account.kind === "key" ? "Delete key — are you sure?" : "Remove — are you sure?"}
          </button>
        ) : (
          <button type="button" className="w3-link" onClick={() => setRemoving(true)}>Remove</button>
        ))}
      </span>
    </li>
  );
}

export function Settings() {
  const controller = useController();
  const state = useAppState();
  const action = useAsyncAction();
  const [dialog, setDialog] = useState<"phrase" | "password" | "import" | "remove" | null>(null);
  const [exporting, setExporting] = useState<AccountMeta | null>(null);

  return (
    <div className="w3-grid">
      <section className="panel">
        <p className="eyebrow">Security</p>
        <h2>Protect this wallet</h2>
        <div className="w3-setting">
          <span><strong>Auto-lock</strong><small>Lock the wallet after this long without activity.</small></span>
          <select data-native value={state.autoLockMinutes} onChange={(event) => void controller.setAutoLockMinutes(Number(event.target.value))} aria-label="Auto-lock delay">
            {[1, 5, 15, 30, 60].map((minutes) => <option key={minutes} value={minutes}>{minutes} minute{minutes === 1 ? "" : "s"}</option>)}
          </select>
        </div>
        <div className="w3-setting">
          <span>
            <strong>Fingerprint or face unlock</strong>
            <small>{state.passkeyAvailable ? "Unlock with this device's biometrics instead of typing the password. The password still works." : "Not available: this browser or device has no built-in biometric passkey support for vault encryption."}</small>
          </span>
          {state.passkeyAvailable && (
            <button type="button" className="button-secondary w3-small" disabled={action.busy} onClick={() => void action.run(() => (state.passkeyEnabled ? controller.disableBiometrics() : controller.enableBiometrics()))}>
              {action.busy ? "Working…" : state.passkeyEnabled ? "Turn off" : "Turn on"}
            </button>
          )}
        </div>
        <ErrorText message={action.error} />
        <div className="w3-setting">
          <span><strong>Wallet password</strong><small>Encrypts the keys stored in this browser.</small></span>
          <button type="button" className="button-secondary w3-small" onClick={() => setDialog("password")}>Change</button>
        </div>
        {state.hasRecoveryPhrase && (
          <div className="w3-setting">
            <span><strong>Recovery phrase</strong><small>The only way to restore your accounts on another device.</small></span>
            <button type="button" className="button-secondary w3-small" onClick={() => setDialog("phrase")}>Reveal</button>
          </div>
        )}
        <div className="w3-setting">
          <span><strong>Test networks</strong><small>Show Sepolia for trying things with valueless test coins.</small></span>
          <label className="w3-check w3-check-inline">
            <input type="checkbox" checked={state.showTestnets} onChange={(event) => void controller.setShowTestnets(event.target.checked)} disabled={!controller.registry.list().some((chain) => chain.testnet)} />
            <span>Show</span>
          </label>
        </div>
      </section>

      <section className="panel">
        <p className="eyebrow">Accounts</p>
        <h2>Manage accounts</h2>
        <ul className="w3-sessions">
          {state.accounts.map((account) => <AccountRow key={account.id} account={account} onExport={setExporting} />)}
        </ul>
        <div className="w3-actions">
          {state.hasRecoveryPhrase && <button type="button" className="button-secondary w3-small" onClick={() => void action.run(() => controller.addAccount())}>Add account</button>}
          <button type="button" className="button-secondary w3-small" onClick={() => setDialog("import")}>Import private key</button>
        </div>
        <h3>Danger zone</h3>
        <p className="muted">Remove the wallet and all its data from this browser. You will need your recovery phrase to use these accounts again.</p>
        <button type="button" className="button-danger-outline w3-small" onClick={() => setDialog("remove")}>Remove wallet…</button>
      </section>

      {dialog === "phrase" && <RevealDialog title="Recovery phrase" warning="Anyone who sees these words can take everything in this wallet." load={(password) => controller.vault.revealMnemonic(password)} onClose={() => setDialog(null)} />}
      {dialog === "password" && <ChangePasswordDialog onClose={() => setDialog(null)} />}
      {dialog === "import" && <ImportKeyDialog onClose={() => setDialog(null)} />}
      {dialog === "remove" && <RemoveWalletDialog onClose={() => setDialog(null)} />}
      {exporting && <RevealDialog title={`Private key — ${exporting.name}`} warning="Anyone who sees this key controls this account." load={(password) => controller.vault.exportPrivateKey(exporting.id, password)} onClose={() => setExporting(null)} />}
    </div>
  );
}
