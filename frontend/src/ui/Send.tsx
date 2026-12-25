import { type FormEvent, useMemo, useState } from "react";
import type { Address } from "viem";

import type { Token } from "../assets/tokens";
import { describeError } from "../lib/errors";
import { formatAmount, formatExact, parseAmount, shortAddress } from "../lib/format";
import { erc20TransferData, maxSendableNative, type TxRequest } from "../tx/prepare";
import type { ScanResult } from "../scan/parse";
import { useAppState, useAsyncAction, useController } from "./hooks";
import { AddressText, ErrorText, Field, Modal, Notice, Spinner } from "./primitives";
import { ScanDialog } from "./Scan";
import { TxReview } from "./TxReview";

interface Draft {
  request: TxRequest;
  summary: string;
  warnings: string[];
}

export function SendDialog({ onClose, initial }: { onClose: () => void; initial?: Extract<ScanResult, { type: "address" | "payment" }> }) {
  const controller = useController();
  const state = useAppState();
  const account = controller.activeAccount!;
  const chain = controller.registry.get(state.chainId);
  const portfolio = state.portfolio.data?.chainId === state.chainId && state.portfolio.data.address === account.address ? state.portfolio.data : undefined;
  // Never treat an unknown balance as zero: without a fresh read from the network, sending is blocked.
  const balanceUnavailable = portfolio
    ? null
    : state.portfolio.status === "error" || !controller.config.providerConfigured
      ? "Your balance could not be read from the network, so this transfer cannot be checked. Try again once balances load."
      : "Your balance is still loading from the network. Try again in a moment.";

  const assets = useMemo(() => {
    const tokens = (portfolio?.tokens ?? []).filter((item) => item.token.trusted && item.balance > 0n && !state.hiddenTokens.includes(`${item.token.chainId}:${item.token.address.toLowerCase()}`));
    return [{ key: "native", symbol: chain.nativeSymbol, decimals: 18, balance: portfolio?.native ?? 0n, token: undefined as Token | undefined }, ...tokens.map((item) => ({ key: item.token.address as string, symbol: item.token.symbol, decimals: item.token.decimals, balance: item.balance, token: item.token as Token | undefined }))];
  }, [portfolio, chain.nativeSymbol, state.hiddenTokens]);

  const initialAsset = initial?.type === "payment" && initial.token ? (assets.find((asset) => asset.key === initial.token)?.key ?? "native") : "native";
  const [assetKey, setAssetKey] = useState(initialAsset);
  const asset = assets.find((item) => item.key === assetKey) ?? assets[0]!;
  const [recipient, setRecipient] = useState(initial?.address ?? "");
  const [amount, setAmount] = useState(() => {
    if (initial?.type !== "payment") return "";
    if (initial.token && initial.tokenAmount !== undefined && asset.token) return formatExact(initial.tokenAmount, asset.decimals);
    if (!initial.token && initial.valueWei !== undefined) return formatExact(initial.valueWei, 18);
    return "";
  });
  const [draft, setDraft] = useState<Draft | null>(null);
  const [sentHash, setSentHash] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const form = useAsyncAction();
  const max = useAsyncAction();
  const external = useAsyncAction();
  const isExternal = account.kind === "external";
  const wrongChainLink = initial?.type === "payment" && initial.chainId !== undefined && initial.chainId !== state.chainId;

  const otherAccounts = state.accounts.filter((item) => item.id !== account.id);

  const review = (event: FormEvent) => {
    event.preventDefault();
    void form.run(async () => {
      if (balanceUnavailable) throw new Error(balanceUnavailable);
      const to = controller.validateRecipient(recipient);
      const value = parseAmount(amount, asset.decimals);
      if (value > asset.balance) throw new Error(`You only have ${formatAmount(asset.balance, asset.decimals, 8)} ${asset.symbol}.`);
      if (asset.token && to === asset.token.address) throw new Error("That is the token's own contract address. Tokens sent there are lost.");

      const warnings: string[] = [];
      const client = controller.registry.client(state.chainId);
      const code = await client.getCode({ address: to });
      if (code && code !== "0x") warnings.push("The recipient is a smart contract, not a personal wallet. Send only if you know it accepts this asset.");
      if (to === account.address) warnings.push("You are sending to the same account you are sending from.");

      // Address poisoning: scammers send dust from addresses that mimic the first and last characters of ones you use.
      const known = new Set<Address>([...state.accounts.map((item) => item.address), ...state.localTxs.flatMap((tx) => (tx.to ? [tx.to] : [])), ...(state.history.data ?? []).filter((entry) => entry.direction === "out" && entry.to).map((entry) => entry.to as Address)]);
      const lookalike = [...known].find((item) => item !== to && item.slice(2, 6).toLowerCase() === to.slice(2, 6).toLowerCase() && item.slice(-4).toLowerCase() === to.slice(-4).toLowerCase());
      if (lookalike) warnings.push(`This address looks like ${shortAddress(lookalike, 6)}, which you have used before, but it is a different address. Compare every character before sending.`);
      else if (!known.has(to)) warnings.push("You have not sent to this address from this wallet before. Double-check it with the recipient.");

      setDraft({
        request: asset.token ? { from: account.address, to: asset.token.address, value: 0n, data: erc20TransferData(to, value) } : { from: account.address, to, value },
        summary: `Send ${formatAmount(value, asset.decimals, 8)} ${asset.symbol} to ${shortAddress(to)}`,
        warnings,
      });
    });
  };

  const fillMax = () => {
    void max.run(async () => {
      if (balanceUnavailable) throw new Error(balanceUnavailable);
      if (asset.token) {
        setAmount(formatExact(asset.balance, asset.decimals));
        return;
      }
      if (isExternal) throw new Error("Your external wallet sets the fee, so enter the amount yourself and leave enough for gas.");
      const to = controller.validateRecipient(recipient || account.address);
      const sendable = await maxSendableNative(controller.registry, state.chainId, account.address, to, "normal");
      if (sendable === 0n) throw new Error(`The balance is too small to cover the network fee.`);
      setAmount(formatExact(sendable, 18));
    });
  };

  if (sentHash) {
    return (
      <Modal title="Transaction submitted" onClose={onClose}>
        <Notice tone="success">The network has your transaction. It will show as pending in Activity until it is confirmed.</Notice>
        <p className="w3-break"><code>{sentHash}</code></p>
        <div className="w3-actions">
          <a className="button button-secondary" href={controller.registry.explorerTx(state.chainId, sentHash)} target="_blank" rel="noopener noreferrer">View on explorer</a>
          <button type="button" onClick={onClose}>Done</button>
        </div>
      </Modal>
    );
  }

  if (draft && !isExternal) {
    return (
      <Modal title="Review transaction" onClose={() => setDraft(null)}>
        <TxReview
          chainId={state.chainId}
          request={draft.request}
          confirmLabel="Sign and send"
          extraWarnings={draft.warnings}
          onCancel={() => setDraft(null)}
          onConfirm={async (prepared) => setSentHash(await controller.submit(prepared, draft.summary, "send"))}
        />
      </Modal>
    );
  }

  if (draft && isExternal) {
    return (
      <Modal title="Confirm in your external wallet" onClose={() => setDraft(null)}>
        <p>{draft.summary} on <strong>{chain.name}</strong>.</p>
        {draft.warnings.map((warning) => <Notice key={warning} tone="warning">{warning}</Notice>)}
        <Notice>This account's key lives in your browser wallet extension. It will open its own confirmation, where you choose the network fee and approve.</Notice>
        <ErrorText message={external.error} />
        <div className="w3-actions">
          <button type="button" className="button-secondary" onClick={() => setDraft(null)} disabled={external.busy}>Back</button>
          <button type="button" disabled={external.busy} onClick={() => void external.run(async () => setSentHash(await controller.submitExternal(state.chainId, draft.request, draft.summary)))}>
            {external.busy ? <Spinner label="Waiting for your wallet…" /> : "Open wallet to confirm"}
          </button>
        </div>
      </Modal>
    );
  }

  return (
    <>
      <Modal title={`Send on ${chain.name}`} onClose={onClose}>
        {!controller.config.canBroadcast && (
          <Notice tone="warning">Your account is view-only until identity verification is complete. <a href={controller.config.kycUrl}>Complete KYC</a> to send.</Notice>
        )}
        {balanceUnavailable && <Notice tone="warning">{balanceUnavailable}</Notice>}
        {wrongChainLink && <Notice tone="warning">The scanned payment link is for a different network (chain {initial?.type === "payment" ? initial.chainId : ""}). You are on {chain.name}.</Notice>}
        <form onSubmit={review} className="w3-form" method="get">
          <Field label="Asset" hint={portfolio ? `Balance: ${formatAmount(asset.balance, asset.decimals, 8)} ${asset.symbol}` : "Balance: not available"}>
            {(id) => (
              <select id={id} data-native value={asset.key} onChange={(event) => { setAssetKey(event.target.value); setAmount(""); }}>
                {assets.map((item) => <option key={item.key} value={item.key}>{item.symbol}{item.token ? ` — ${item.token.name}` : ` — ${chain.nativeName}`}</option>)}
              </select>
            )}
          </Field>
          <Field label="Recipient address">
            {(id) => (
              <div className="w3-inline">
                <input id={id} value={recipient} onChange={(event) => setRecipient(event.target.value)} placeholder="0x…" autoComplete="off" autoCapitalize="off" spellCheck={false} data-autofocus="" />
                <button type="button" className="button-secondary" onClick={() => setScanning(true)}>Scan</button>
              </div>
            )}
          </Field>
          {otherAccounts.length > 0 && (
            <p className="w3-quick">
              My accounts:{" "}
              {otherAccounts.map((item) => (
                <button type="button" key={item.id} className="w3-link" onClick={() => setRecipient(item.address)}>{item.name}</button>
              ))}
            </p>
          )}
          <Field label={`Amount (${asset.symbol})`}>
            {(id) => (
              <div className="w3-inline">
                <input id={id} value={amount} onChange={(event) => setAmount(event.target.value)} inputMode="decimal" placeholder="0.0" autoComplete="off" />
                <button type="button" className="button-secondary" onClick={fillMax} disabled={max.busy}>{max.busy ? "…" : "Max"}</button>
              </div>
            )}
          </Field>
          <ErrorText message={form.error ?? max.error} />
          <div className="w3-actions">
            <button type="button" className="button-secondary" onClick={onClose}>Cancel</button>
            <button type="submit" disabled={form.busy || !controller.config.canBroadcast || !recipient.trim() || !amount.trim()}>{form.busy ? <Spinner label="Checking…" /> : "Review"}</button>
          </div>
        </form>
        <p className="muted w3-fineprint">Sending from <AddressText address={account.address} /> ({account.name}). Blockchain transfers cannot be reversed.</p>
      </Modal>
      {scanning && (
        <ScanDialog
          title="Scan recipient"
          accept={["address", "payment"]}
          onClose={() => setScanning(false)}
          onResult={(result) => {
            setScanning(false);
            if (result.type === "address" || result.type === "payment") {
              setRecipient(result.address);
              try {
                if (result.type === "payment" && !result.token && result.valueWei !== undefined && assetKey === "native") setAmount(formatExact(result.valueWei, 18));
              } catch (error) {
                form.setError(describeError(error));
              }
            }
          }}
        />
      )}
    </>
  );
}
