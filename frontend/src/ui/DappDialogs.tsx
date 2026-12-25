import { useMemo } from "react";

import type { PendingDappRequest } from "../state/controller";
import type { PeerInfo, VerifyInfo, WcProposal } from "../walletconnect/service";
import { useAppState, useAsyncAction, useController } from "./hooks";
import { AddressText, ErrorText, Modal, Notice, Spinner } from "./primitives";
import { TxReview } from "./TxReview";

function PeerHeader({ peer, verify }: { peer: PeerInfo; verify: VerifyInfo }) {
  return (
    <>
      <div className="w3-peer">
        <span className="w3-asset-mark" aria-hidden="true">{peer.name.slice(0, 1).toUpperCase()}</span>
        <span><strong>{peer.name}</strong><small>{peer.url || "No website provided"}</small></span>
      </div>
      {verify.isScam && <Notice tone="danger"><strong>Known malicious site.</strong> WalletConnect's security service has flagged this domain as a scam. Reject this request.</Notice>}
      {!verify.isScam && verify.validation === "INVALID" && <Notice tone="danger"><strong>Domain mismatch.</strong> This request did not come from the website it claims to be{verify.origin ? ` (it came from ${verify.origin})` : ""}. This is a common phishing technique.</Notice>}
      {!verify.isScam && verify.validation === "UNKNOWN" && <Notice tone="warning">The app's domain could not be verified. Continue only if you opened this app yourself and trust it.</Notice>}
      {!verify.isScam && verify.validation === "VALID" && <Notice tone="success">Domain verified: {verify.origin || peer.url}</Notice>}
    </>
  );
}

function ProposalDialog({ proposal }: { proposal: WcProposal }) {
  const controller = useController();
  const action = useAsyncAction();
  const account = controller.activeAccount;
  const blocked = proposal.unsupported.length > 0 || proposal.verify.isScam || !account || account.kind === "external";
  return (
    <Modal title="Connection request" onClose={() => void controller.rejectProposal()}>
      <PeerHeader peer={proposal.peer} verify={proposal.verify} />
      <p>This app wants to connect to your wallet. If you approve, it can:</p>
      <ul className="w3-facts">
        <li>See the address and balances of <strong>{account?.name}</strong> {account && <AddressText address={account.address} />}</li>
        <li>Ask you to approve transactions and signatures — each one is shown to you first</li>
      </ul>
      <p className="muted">It cannot move funds without your approval, and it never sees your keys.</p>
      <p className="muted">Networks: {proposal.requestedChains.length > 0 ? proposal.requestedChains.map((id) => controller.registry.get(id).name).join(", ") : "none of the wallet's networks were requested"}</p>
      {proposal.unsupported.length > 0 && <Notice tone="danger">This app requires features the wallet does not support ({proposal.unsupported.slice(0, 4).join(", ")}), so it cannot connect.</Notice>}
      {account?.kind === "external" && <Notice tone="warning">Switch to an account whose key is in this wallet. Extension-wallet accounts connect to apps through their own extension.</Notice>}
      <ErrorText message={action.error} />
      <div className="w3-actions">
        <button type="button" className="button-secondary" disabled={action.busy} onClick={() => void controller.rejectProposal()}>Reject</button>
        <button type="button" disabled={blocked || action.busy} onClick={() => void action.run(() => controller.approveProposal())}>{action.busy ? <Spinner label="Connecting…" /> : "Connect"}</button>
      </div>
    </Modal>
  );
}

function RequestDialog({ pending }: { pending: PendingDappRequest }) {
  const controller = useController();
  const action = useAsyncAction();
  const { request, parsed } = pending;
  const chain = controller.registry.get(parsed.chainId);
  const txRequest = useMemo(
    () => (parsed.kind === "send-transaction" ? { from: parsed.from, to: parsed.to, value: parsed.value, data: parsed.data } : null),
    [parsed],
  );
  const reject = () => void controller.rejectDappRequest();

  if (parsed.kind === "send-transaction") {
    if (!txRequest) return null;
    return (
      <Modal title="Transaction request" onClose={reject}>
        <PeerHeader peer={request.peer} verify={request.verify} />
        <TxReview chainId={parsed.chainId} request={txRequest} gasHint={parsed.gas} confirmLabel="Sign and send" onCancel={reject} onConfirm={(prepared) => controller.approveDappRequest(prepared)} />
      </Modal>
    );
  }

  return (
    <Modal title="Signature request" onClose={reject} wide={parsed.kind === "typed-data"}>
      <PeerHeader peer={request.peer} verify={request.verify} />
      <dl className="w3-details">
        <div><dt>Network</dt><dd>{chain.name}</dd></div>
        <div><dt>Account</dt><dd><AddressText address={parsed.address} full /></dd></div>
      </dl>
      {parsed.kind === "personal-sign" && (
        <>
          <p className="eyebrow">Message to sign</p>
          {parsed.messageText !== null ? <pre className="w3-message">{parsed.messageText}</pre> : (
            <>
              <Notice tone="warning">This message is not readable text. Signing data you cannot read can authorise actions you did not intend.</Notice>
              <pre className="w3-message">{parsed.messageHex}</pre>
            </>
          )}
          <p className="muted">Signing a message does not cost a fee and does not move funds by itself.</p>
        </>
      )}
      {parsed.kind === "typed-data" && (
        <>
          {parsed.grantsSpending && (
            <Notice tone="danger"><strong>This signature can authorise spending.</strong> “{parsed.typedData.primaryType}” messages let the app move your tokens later without another confirmation. Check the spender and amount below.</Notice>
          )}
          <p className="eyebrow">{parsed.typedData.primaryType} · {String(parsed.typedData.domain.name ?? "unnamed contract")}</p>
          {typeof parsed.typedData.domain.verifyingContract === "string" && <p className="muted">Verifying contract: <AddressText address={parsed.typedData.domain.verifyingContract} full /></p>}
          <pre className="w3-message">{JSON.stringify(parsed.typedData.message, null, 2)}</pre>
        </>
      )}
      <ErrorText message={action.error} />
      <div className="w3-actions">
        <button type="button" className="button-secondary" disabled={action.busy} onClick={reject}>Reject</button>
        <button type="button" disabled={action.busy || request.verify.isScam} onClick={() => void action.run(() => controller.approveDappRequest())}>{action.busy ? <Spinner label="Signing…" /> : "Sign"}</button>
      </div>
    </Modal>
  );
}

/** WalletConnect prompts take priority over everything else on screen. */
export function DappDialogs() {
  const state = useAppState();
  if (state.wc.request) return <RequestDialog key={state.wc.request.request.id} pending={state.wc.request} />;
  if (state.wc.proposal) return <ProposalDialog key={state.wc.proposal.id} proposal={state.wc.proposal} />;
  return null;
}
