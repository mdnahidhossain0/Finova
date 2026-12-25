import { type ReactNode, useEffect, useId, useRef, useState } from "react";

import { shortAddress } from "../lib/format";

export function Notice({ tone = "info", children }: { tone?: "info" | "warning" | "danger" | "success"; children: ReactNode }) {
  return (
    <div className={`w3-notice w3-notice-${tone}`} role={tone === "danger" || tone === "warning" ? "alert" : undefined}>
      {children}
    </div>
  );
}

export function ErrorText({ message }: { message: string | null | undefined }) {
  if (!message) return null;
  return (
    <p className="w3-error" role="alert">
      {message}
    </p>
  );
}

export function Spinner({ label }: { label: string }) {
  return (
    <span className="w3-spinner-wrap" role="status">
      <span className="w3-spinner" aria-hidden="true" />
      {label}
    </span>
  );
}

const FOCUSABLE = 'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function Modal({ title, onClose, children, wide = false }: { title: string; onClose?: () => void; children: ReactNode; wide?: boolean }) {
  const titleId = useId();
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const panel = panelRef.current;
    (panel?.querySelector<HTMLElement>("[data-autofocus]") ?? panel?.querySelector<HTMLElement>(FOCUSABLE))?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && onClose) {
        event.stopPropagation();
        onClose();
        return;
      }
      if (event.key !== "Tab" || !panel) return;
      const items = [...panel.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((item) => item.offsetParent !== null);
      const first = items[0];
      const last = items[items.length - 1];
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("keydown", onKey, true);
      previous?.focus?.();
    };
    // The dialog manages focus once, when it opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="w3-overlay">
      <div className={`w3-modal${wide ? " w3-modal-wide" : ""}`} role="dialog" aria-modal="true" aria-labelledby={titleId} ref={panelRef}>
        <header className="w3-modal-header">
          <h2 id={titleId}>{title}</h2>
          {onClose && (
            <button type="button" className="w3-icon-button" onClick={onClose} aria-label="Close">
              ×
            </button>
          )}
        </header>
        <div className="w3-modal-body">{children}</div>
      </div>
    </div>
  );
}

export function CopyButton({ value, label = "Copy", className = "button-secondary w3-small" }: { value: string; label?: string; className?: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  return (
    <button
      type="button"
      className={className}
      onClick={() => {
        navigator.clipboard.writeText(value).then(
          () => setState("copied"),
          () => setState("failed"),
        );
        window.setTimeout(() => setState("idle"), 1600);
      }}
    >
      {state === "copied" ? "Copied" : state === "failed" ? "Copy blocked" : label}
    </button>
  );
}

export function AddressText({ address, full = false }: { address: string; full?: boolean }) {
  return (
    <code className="w3-address" title={address}>
      {full ? address : shortAddress(address)}
    </code>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="w3-field">
      <label htmlFor={id}>{label}</label>
      {children(id)}
      {hint && <small>{hint}</small>}
    </div>
  );
}

export function PasswordInput({ id, value, onChange, autoComplete, autoFocus }: { id: string; value: string; onChange: (value: string) => void; autoComplete: string; autoFocus?: boolean }) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="w3-password">
      <input
        id={id}
        type={visible ? "text" : "password"}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        autoComplete={autoComplete}
        autoCapitalize="off"
        spellCheck={false}
        data-autofocus={autoFocus ? "" : undefined}
      />
      <button type="button" className="button-secondary w3-small" onClick={() => setVisible((current) => !current)} aria-pressed={visible}>
        {visible ? "Hide" : "Show"}
      </button>
    </div>
  );
}
