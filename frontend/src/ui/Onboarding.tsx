import { type FormEvent, useMemo, useState } from "react";

import { randomBytes } from "../lib/bytes";
import { createMnemonic, type MnemonicLength, parseMnemonic, parsePrivateKey } from "../vault/keys";
import { assessPassword } from "../vault/password";
import { useAsyncAction, useController } from "./hooks";
import { ErrorText, Field, Notice, PasswordInput, Spinner } from "./primitives";

type Step = "choose" | "create-password" | "show-phrase" | "confirm-phrase" | "import";

function PasswordFields({ password, confirm, onPassword, onConfirm }: { password: string; confirm: string; onPassword: (value: string) => void; onConfirm: (value: string) => void }) {
  const assessment = password ? assessPassword(password) : null;
  return (
    <>
      <Field label="Wallet password" hint={assessment ? <span className={assessment.ok ? "w3-ok" : "w3-bad"}>{assessment.message}</span> : "Encrypts your keys in this browser. It is separate from your Finova sign-in password."}>
        {(id) => <PasswordInput id={id} value={password} onChange={onPassword} autoComplete="new-password" autoFocus />}
      </Field>
      {assessment && (
        <div className="w3-strength" aria-hidden="true">
          {[1, 2, 3].map((level) => (
            <span key={level} className={assessment.score >= level ? "is-on" : ""} />
          ))}
        </div>
      )}
      <Field label="Confirm password" hint={confirm && confirm !== password ? <span className="w3-bad">Passwords do not match.</span> : undefined}>
        {(id) => <PasswordInput id={id} value={confirm} onChange={onConfirm} autoComplete="new-password" />}
      </Field>
    </>
  );
}

function pickPositions(total: number): number[] {
  const picked = new Set<number>();
  while (picked.size < 3) picked.add(randomBytes(1)[0]! % total);
  return [...picked].sort((a, b) => a - b);
}

export function Onboarding() {
  const controller = useController();
  const action = useAsyncAction();
  const [step, setStep] = useState<Step>("choose");
  const [length, setLength] = useState<MnemonicLength>(12);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [understood, setUnderstood] = useState(false);
  const [mnemonic, setMnemonic] = useState("");
  const [revealed, setRevealed] = useState(false);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [importKind, setImportKind] = useState<"phrase" | "key">("phrase");
  const [secret, setSecret] = useState("");

  const words = useMemo(() => (mnemonic ? mnemonic.split(" ") : []), [mnemonic]);
  const positions = useMemo(() => (words.length ? pickPositions(words.length) : []), [words]);
  const passwordOk = assessPassword(password).ok && password === confirm && understood;

  const reset = () => {
    setStep("choose");
    setPassword("");
    setConfirm("");
    setUnderstood(false);
    setMnemonic("");
    setRevealed(false);
    setAnswers({});
    setSecret("");
    action.setError(null);
  };

  const consent = (
    <label className="w3-check">
      <input type="checkbox" checked={understood} onChange={(event) => setUnderstood(event.target.checked)} />
      <span>I understand that nobody — including Finova — can recover this password or my recovery phrase. If I lose both, the funds are lost.</span>
    </label>
  );

  if (step === "choose") {
    return (
      <section className="panel w3-onboarding">
        <p className="eyebrow">Web3 wallet</p>
        <h1>Your keys, in your browser</h1>
        <p className="muted">
          This is a non-custodial wallet for Ethereum-compatible networks. Your recovery phrase and private keys are created and encrypted on this device and are never sent to Finova's servers.
        </p>
        <div className="w3-choice-grid">
          <button type="button" className="w3-choice" onClick={() => setStep("create-password")}>
            <strong>Create a new wallet</strong>
            <span>Generate a fresh recovery phrase and back it up.</span>
          </button>
          <button type="button" className="w3-choice" onClick={() => setStep("import")}>
            <strong>Import an existing wallet</strong>
            <span>Use a 12- or 24-word phrase (for example from MetaMask) or a private key.</span>
          </button>
        </div>
        <ul className="w3-facts">
          <li>Works on Ethereum, Polygon, BNB Chain, Arbitrum, OP Mainnet and Base.</li>
          <li>Same derivation path as MetaMask, so the same phrase gives the same addresses.</li>
          <li>The vault is stored only in this browser profile. Keep your recovery phrase to restore it elsewhere.</li>
        </ul>
      </section>
    );
  }

  if (step === "create-password") {
    const submit = (event: FormEvent) => {
      event.preventDefault();
      if (!passwordOk) return;
      setMnemonic(createMnemonic(length));
      setStep("show-phrase");
    };
    return (
      <section className="panel w3-onboarding">
        <button type="button" className="w3-link" onClick={reset}>← Back</button>
        <p className="eyebrow">Step 1 of 3</p>
        <h1>Protect your wallet</h1>
        <form onSubmit={submit} className="w3-form" method="get">
          <fieldset className="w3-segmented">
            <legend>Recovery phrase length</legend>
            {[12, 24].map((count) => (
              <label key={count} className={length === count ? "is-selected" : ""}>
                <input type="radio" name="length" checked={length === count} onChange={() => setLength(count as MnemonicLength)} />
                {count} words{count === 24 ? " (256-bit)" : " (128-bit)"}
              </label>
            ))}
          </fieldset>
          <PasswordFields password={password} confirm={confirm} onPassword={setPassword} onConfirm={setConfirm} />
          {consent}
          <button type="submit" disabled={!passwordOk}>Continue</button>
        </form>
      </section>
    );
  }

  if (step === "show-phrase") {
    return (
      <section className="panel w3-onboarding">
        <button type="button" className="w3-link" onClick={reset}>← Start over</button>
        <p className="eyebrow">Step 2 of 3</p>
        <h1>Write down your recovery phrase</h1>
        <Notice tone="warning">
          <strong>Anyone with these words can take your funds.</strong> Write them on paper in order and store it somewhere safe. Do not screenshot, email or paste them anywhere. Finova staff will never ask for them.
        </Notice>
        <ol className={`w3-phrase${revealed ? "" : " is-hidden"}`} aria-label="Recovery phrase" aria-hidden={!revealed}>
          {words.map((word, index) => (
            <li key={index}>
              <span>{index + 1}</span>
              {revealed ? word : "•••••"}
            </li>
          ))}
        </ol>
        <div className="w3-actions">
          <button type="button" className="button-secondary" onClick={() => setRevealed((current) => !current)}>
            {revealed ? "Hide words" : "Reveal words"}
          </button>
          <button type="button" disabled={!revealed} onClick={() => { setRevealed(false); setStep("confirm-phrase"); }}>
            I wrote it down
          </button>
        </div>
      </section>
    );
  }

  if (step === "confirm-phrase") {
    const allCorrect = positions.every((position) => (answers[position] ?? "").trim().toLowerCase() === words[position]);
    const submit = (event: FormEvent) => {
      event.preventDefault();
      if (!allCorrect) {
        action.setError("One or more words do not match. Check your written copy.");
        return;
      }
      void action.run(() => controller.createWallet(mnemonic, password));
    };
    return (
      <section className="panel w3-onboarding">
        <button type="button" className="w3-link" onClick={() => setStep("show-phrase")}>← Show the phrase again</button>
        <p className="eyebrow">Step 3 of 3</p>
        <h1>Confirm your backup</h1>
        <p className="muted">Enter the requested words from your written copy.</p>
        <form onSubmit={submit} className="w3-form" method="get">
          {positions.map((position, index) => (
            <Field key={position} label={`Word #${position + 1}`}>
              {(id) => (
                <input
                  id={id}
                  value={answers[position] ?? ""}
                  onChange={(event) => setAnswers((current) => ({ ...current, [position]: event.target.value }))}
                  autoComplete="off"
                  autoCapitalize="off"
                  spellCheck={false}
                  data-autofocus={index === 0 ? "" : undefined}
                />
              )}
            </Field>
          ))}
          <ErrorText message={action.error} />
          <button type="submit" disabled={action.busy}>{action.busy ? <Spinner label="Encrypting wallet…" /> : "Create wallet"}</button>
        </form>
      </section>
    );
  }

  const submitImport = (event: FormEvent) => {
    event.preventDefault();
    if (!passwordOk) return;
    void action.run(async () => {
      if (importKind === "phrase") await controller.createWallet(parseMnemonic(secret), password);
      else await controller.importPrivateKeyWallet(parsePrivateKey(secret), password);
      setSecret("");
    });
  };
  return (
    <section className="panel w3-onboarding">
      <button type="button" className="w3-link" onClick={reset}>← Back</button>
      <p className="eyebrow">Import</p>
      <h1>Import an existing wallet</h1>
      <Notice tone="warning">Only enter a recovery phrase on a device and network you trust. It is encrypted here and never leaves this browser.</Notice>
      <form onSubmit={submitImport} className="w3-form" method="get">
        <fieldset className="w3-segmented">
          <legend>What are you importing?</legend>
          <label className={importKind === "phrase" ? "is-selected" : ""}>
            <input type="radio" name="kind" checked={importKind === "phrase"} onChange={() => { setImportKind("phrase"); setSecret(""); }} />
            Recovery phrase
          </label>
          <label className={importKind === "key" ? "is-selected" : ""}>
            <input type="radio" name="kind" checked={importKind === "key"} onChange={() => { setImportKind("key"); setSecret(""); }} />
            Private key
          </label>
        </fieldset>
        <Field label={importKind === "phrase" ? "Recovery phrase (12 or 24 words)" : "Private key (64 hex characters)"}>
          {(id) => (
            <textarea id={id} className="w3-secret-input" rows={importKind === "phrase" ? 3 : 2} value={secret} onChange={(event) => setSecret(event.target.value)} autoComplete="off" autoCapitalize="off" spellCheck={false} />
          )}
        </Field>
        <PasswordFields password={password} confirm={confirm} onPassword={setPassword} onConfirm={setConfirm} />
        {consent}
        <ErrorText message={action.error} />
        <button type="submit" disabled={!passwordOk || !secret.trim() || action.busy}>{action.busy ? <Spinner label="Encrypting wallet…" /> : "Import wallet"}</button>
      </form>
    </section>
  );
}
