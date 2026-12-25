import { type FormEvent, useRef, useState } from "react";

import { useAppState, useAsyncAction, useController } from "./hooks";
import { ErrorText, Field, Modal, Notice, PasswordInput, Spinner } from "./primitives";

export function Unlock() {
  const controller = useController();
  const state = useAppState();
  const action = useAsyncAction();
  const [password, setPassword] = useState("");
  const failures = useRef(0);
  const [forgetting, setForgetting] = useState(false);
  const [confirmText, setConfirmText] = useState("");
  const forget = useAsyncAction();

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!password) return;
    void action.run(async () => {
      // Slow repeated guesses in the UI; the scrypt cost protects the stored vault itself.
      if (failures.current >= 3) await new Promise((resolve) => setTimeout(resolve, Math.min(30_000, 1000 * 2 ** (failures.current - 3))));
      try {
        await controller.unlock(password);
        failures.current = 0;
      } catch (error) {
        failures.current += 1;
        throw error;
      } finally {
        setPassword("");
      }
    });
  };

  return (
    <section className="panel w3-onboarding w3-unlock">
      <p className="eyebrow">Web3 wallet</p>
      <h1>Unlock your wallet</h1>
      <p className="muted">Your keys are encrypted in this browser. Enter your wallet password to use them.</p>
      <form onSubmit={submit} className="w3-form" method="get">
        <Field label="Wallet password">{(id) => <PasswordInput id={id} value={password} onChange={setPassword} autoComplete="current-password" autoFocus />}</Field>
        <ErrorText message={action.error} />
        <div className="w3-actions">
          <button type="submit" disabled={action.busy || !password}>{action.busy ? <Spinner label="Unlocking…" /> : "Unlock"}</button>
          {state.passkeyEnabled && state.passkeyAvailable && (
            <button type="button" className="button-secondary" disabled={action.busy} onClick={() => void action.run(() => controller.unlockWithBiometrics())}>
              Use fingerprint or face
            </button>
          )}
        </div>
      </form>
      <p className="muted w3-fineprint">
        Forgot the password? It cannot be reset.{" "}
        <button type="button" className="w3-link" onClick={() => setForgetting(true)}>Remove this wallet and import it again with your recovery phrase</button>.
      </p>
      {forgetting && (
        <Modal title="Remove wallet from this browser" onClose={() => setForgetting(false)}>
          <Notice tone="danger">
            <strong>This deletes the encrypted keys stored in this browser.</strong> Your funds stay on the blockchain, but you can only reach them again with your recovery phrase or private keys. Without them, the funds are lost permanently.
          </Notice>
          <Field label="Type DELETE to confirm">
            {(id) => <input id={id} value={confirmText} onChange={(event) => setConfirmText(event.target.value)} autoComplete="off" data-autofocus="" />}
          </Field>
          <ErrorText message={forget.error} />
          <div className="w3-actions">
            <button type="button" className="button-secondary" onClick={() => setForgetting(false)}>Keep wallet</button>
            <button type="button" className="button-danger" disabled={confirmText !== "DELETE" || forget.busy} onClick={() => void forget.run(() => controller.forgetWallet())}>Remove wallet</button>
          </div>
        </Modal>
      )}
    </section>
  );
}
