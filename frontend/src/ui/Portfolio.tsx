import { type FormEvent, useState } from "react";

import type { TokenBalance } from "../assets/portfolio";
import { tokenKey } from "../assets/tokens";
import { formatAmount } from "../lib/format";
import { useAppState, useAsyncAction, useController } from "./hooks";
import { AddressText, ErrorText, Field, Modal, Notice, Spinner } from "./primitives";

function AddTokenDialog({ onClose }: { onClose: () => void }) {
  const controller = useController();
  const state = useAppState();
  const action = useAsyncAction();
  const [address, setAddress] = useState("");
  const chain = controller.registry.get(state.chainId);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void action.run(async () => {
      await controller.addCustomToken(address);
      onClose();
    });
  };
  return (
    <Modal title={`Add a token on ${chain.name}`} onClose={onClose}>
      <p className="muted">Paste the token's contract address from the project's official site or the block explorer. The wallet reads its symbol and decimals from the contract.</p>
      <form onSubmit={submit} className="w3-form" method="get">
        <Field label="Token contract address">
          {(id) => <input id={id} value={address} onChange={(event) => setAddress(event.target.value)} placeholder="0x…" autoComplete="off" spellCheck={false} data-autofocus="" />}
        </Field>
        <ErrorText message={action.error} />
        <div className="w3-actions">
          <button type="button" className="button-secondary" onClick={onClose}>Cancel</button>
          <button type="submit" disabled={action.busy || !address.trim()}>{action.busy ? <Spinner label="Reading contract…" /> : "Add token"}</button>
        </div>
      </form>
    </Modal>
  );
}

function TokenRow({ item, explorer }: { item: TokenBalance; explorer: string }) {
  const controller = useController();
  const { token } = item;
  return (
    <li className="w3-asset">
      <span className="w3-asset-mark" aria-hidden="true">{token.symbol.slice(0, 1).toUpperCase()}</span>
      <span className="w3-asset-name">
        <strong>{token.symbol}</strong>
        <small>
          {token.name} · <a href={explorer} target="_blank" rel="noopener noreferrer"><AddressText address={token.address} /></a>
        </small>
      </span>
      <span className="w3-asset-balance">
        <strong>{formatAmount(item.balance, token.decimals)}</strong>
        <span className="w3-asset-actions">
          {token.source === "discovered" && <button type="button" className="w3-link" onClick={() => void controller.trustToken(token)}>Trust</button>}
          {token.source !== "curated" && <button type="button" className="w3-link" onClick={() => void controller.hideToken(token)}>Hide</button>}
        </span>
      </span>
    </li>
  );
}

export function Portfolio() {
  const controller = useController();
  const state = useAppState();
  const [adding, setAdding] = useState(false);
  const chain = controller.registry.get(state.chainId);
  const { portfolio } = state;
  const data = portfolio.data;

  if (!controller.config.providerConfigured) {
    return (
      <Notice tone="danger">
        <strong>Balances cannot be loaded.</strong> The server has no blockchain data provider configured (ALCHEMY_API_KEY). Your wallet and keys are unaffected; an administrator needs to add the key.
      </Notice>
    );
  }
  if (!data) {
    if (portfolio.status === "error") return <Notice tone="danger"><strong>Could not load balances.</strong> {portfolio.error} <button type="button" className="w3-link" onClick={() => void controller.refresh({ force: true })}>Try again</button></Notice>;
    return <Spinner label={`Reading balances from ${chain.name}…`} />;
  }

  const visible = data.tokens.filter((item) => !state.hiddenTokens.includes(tokenKey(item.token)));
  const trusted = visible.filter((item) => item.token.trusted && (item.balance > 0n || item.token.source === "custom"));
  const unverified = visible.filter((item) => !item.token.trusted);

  return (
    <>
      {portfolio.error && <Notice tone="warning">Showing the last balances read. Latest update failed: {portfolio.error}</Notice>}
      <ul className="w3-assets">
        <li className="w3-asset w3-asset-native">
          <span className="w3-asset-mark" aria-hidden="true">{chain.nativeSymbol.slice(0, 1)}</span>
          <span className="w3-asset-name"><strong>{chain.nativeSymbol}</strong><small>{chain.nativeName} · native coin</small></span>
          <span className="w3-asset-balance"><strong>{formatAmount(data.native, 18)}</strong></span>
        </li>
        {trusted.map((item) => <TokenRow key={item.token.address} item={item} explorer={controller.registry.explorerAddress(state.chainId, item.token.address)} />)}
      </ul>
      {trusted.length === 0 && <p className="muted">No token balances on {chain.name} yet.</p>}
      <div className="w3-actions">
        <button type="button" className="button-secondary w3-small" onClick={() => setAdding(true)}>Add token</button>
      </div>
      {data.unreadable.length > 0 && <Notice tone="warning">Could not read the balance of {data.unreadable.join(", ")} on {chain.name} just now. It will be retried on the next block.</Notice>}
      {data.discoveryNote && <Notice>{data.discoveryNote}</Notice>}
      {unverified.length > 0 && (
        <details className="w3-unverified">
          <summary>{unverified.length} unverified token{unverified.length === 1 ? "" : "s"} found at this address</summary>
          <Notice tone="warning">
            Anyone can send tokens to any address, and scam tokens often copy real names. Do not visit links in token names or try to sell tokens you did not expect. Choose “Trust” only after checking the contract address.
          </Notice>
          <ul className="w3-assets">
            {unverified.map((item) => (
              <div key={item.token.address} className={item.flaggedSpam ? "w3-flagged" : ""}>
                {item.flaggedSpam && <span className="status w3-status-danger">Likely spam</span>}
                <TokenRow item={item} explorer={controller.registry.explorerAddress(state.chainId, item.token.address)} />
              </div>
            ))}
          </ul>
        </details>
      )}
      {adding && <AddTokenDialog onClose={() => setAdding(false)} />}
    </>
  );
}
