import { useEffect, useMemo, useState } from "react";
import type { Address } from "viem";

import type { Token } from "../assets/tokens";
import { FEE_TIER_NAMES, type FeeTierName } from "../chains/fees";
import { describeError } from "../lib/errors";
import { formatAmount, formatGwei } from "../lib/format";
import { type DecodedCall, decodeCall, grantsSpendingPower } from "../tx/decode";
import type { PreparedTx, TxRequest } from "../tx/prepare";
import { useAppState, useAsyncAction, useController } from "./hooks";
import { AddressText, ErrorText, Notice, Spinner } from "./primitives";

const TIER_LABEL: Record<FeeTierName, string> = { slow: "Slow", normal: "Normal", fast: "Fast" };

function useKnownTokens(chainId: number): (address: Address) => Token | undefined {
  const state = useAppState();
  return useMemo(() => {
    const tokens = new Map<string, Token>();
    for (const item of state.portfolio.data?.chainId === chainId ? state.portfolio.data.tokens : []) tokens.set(item.token.address, item.token);
    for (const token of state.customTokens) if (token.chainId === chainId) tokens.set(token.address, token);
    return (address: Address) => tokens.get(address);
  }, [state.portfolio.data, state.customTokens, chainId]);
}

function CallDescription({ call, chainId, request }: { call: DecodedCall; chainId: number; request: TxRequest }) {
  const controller = useController();
  const lookup = useKnownTokens(chainId);
  const native = controller.registry.get(chainId).nativeSymbol;
  const tokenAmount = (tokenAddress: Address, amount: bigint) => {
    const token = lookup(tokenAddress);
    return token ? `${formatAmount(amount, token.decimals, 8)} ${token.symbol}` : `${amount.toString()} base units of an unrecognised token`;
  };
  switch (call.kind) {
    case "native-transfer":
      return <p>Send <strong>{formatAmount(request.value, 18, 8)} {native}</strong> to <AddressText address={request.to!} full /></p>;
    case "erc20-transfer":
      return <p>Send <strong>{tokenAmount(call.token, call.amount)}</strong> to <AddressText address={call.to} full /></p>;
    case "erc20-approve":
      return (
        <p>
          Allow <AddressText address={call.spender} full /> to spend <strong>{call.unlimited ? "an unlimited amount" : tokenAmount(call.token, call.amount)}</strong> of token <AddressText address={call.token} />.
        </p>
      );
    case "erc20-transfer-from":
      return <p>Move <strong>{tokenAmount(call.token, call.amount)}</strong> from <AddressText address={call.from} /> to <AddressText address={call.to} full /></p>;
    case "approve-all":
      return <p>{call.approved ? "Give" : "Remove"} <AddressText address={call.operator} full /> {call.approved ? "control of every item you hold" : "control"} in collection <AddressText address={call.collection} />.</p>;
    case "contract-deploy":
      return <p>Deploy a new contract.</p>;
    case "contract-call":
      return (
        <p>
          Call contract <AddressText address={call.to} full /> (function <code>{call.selector}</code>)
          {request.value > 0n && <> and send it <strong>{formatAmount(request.value, 18, 8)} {native}</strong></>}. The wallet cannot decode what this call does.
        </p>
      );
  }
}

export interface TxReviewProps {
  chainId: number;
  request: TxRequest;
  gasHint?: bigint;
  confirmLabel: string;
  extraWarnings?: string[];
  onConfirm: (prepared: PreparedTx) => Promise<void>;
  onCancel: () => void;
}

/** Final confirmation for any transaction signed by a key in this wallet. */
export function TxReview({ chainId, request, gasHint, confirmLabel, extraWarnings = [], onConfirm, onCancel }: TxReviewProps) {
  const controller = useController();
  const chain = controller.registry.get(chainId);
  const submit = useAsyncAction();
  const [tier, setTier] = useState<FeeTierName>("normal");
  const [prepared, setPrepared] = useState<PreparedTx | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [acknowledged, setAcknowledged] = useState(false);
  const call = useMemo(() => decodeCall(request.to, request.data), [request.to, request.data]);
  const risky = grantsSpendingPower(call) || call.kind === "contract-call" || call.kind === "contract-deploy";

  useEffect(() => {
    let cancelled = false;
    setPrepared(null);
    setLoadError(null);
    controller.prepare(chainId, request, tier, gasHint).then(
      (result) => !cancelled && setPrepared(result.prepared),
      (error: unknown) => !cancelled && setLoadError(describeError(error)),
    );
    return () => {
      cancelled = true;
    };
  }, [controller, chainId, request, tier, gasHint]);

  return (
    <div className="w3-review">
      <div className="w3-review-what">
        <p className="eyebrow">You are about to</p>
        <CallDescription call={call} chainId={chainId} request={request} />
      </div>
      {grantsSpendingPower(call) && (
        <Notice tone="danger">
          <strong>This grants spending permission.</strong> The address above will be able to move these assets without asking again{call.kind === "erc20-approve" && call.unlimited ? ", with no limit" : ""}. Approve only apps you trust.
        </Notice>
      )}
      {extraWarnings.map((warning) => (
        <Notice key={warning} tone="warning">{warning}</Notice>
      ))}
      <dl className="w3-details">
        <div><dt>Network</dt><dd>{chain.name}</dd></div>
        <div><dt>From</dt><dd><AddressText address={request.from} full /></dd></div>
        {prepared && (
          <>
            <div><dt>Estimated network fee</dt><dd>{formatAmount(prepared.expectedNetworkFee, 18, 8)} {chain.nativeSymbol}</dd></div>
            <div><dt>Maximum network fee</dt><dd>{formatAmount(prepared.maxNetworkFee, 18, 8)} {chain.nativeSymbol}</dd></div>
            <div>
              <dt>Gas</dt>
              <dd>
                {prepared.gas.toLocaleString()} units ·{" "}
                {prepared.fee.type === "eip1559"
                  ? `max ${formatGwei(prepared.fee.maxFeePerGas)} gwei, tip ${formatGwei(prepared.fee.maxPriorityFeePerGas)} gwei`
                  : `${formatGwei(prepared.fee.gasPrice)} gwei`}
                {prepared.l1Fee > 0n && ` · includes L1 data fee ${formatAmount(prepared.l1Fee, 18, 8)} ${chain.nativeSymbol}`}
              </dd>
            </div>
            <div><dt>Nonce</dt><dd>{prepared.nonce}</dd></div>
          </>
        )}
      </dl>
      <fieldset className="w3-segmented">
        <legend>Speed</legend>
        {FEE_TIER_NAMES.map((name) => (
          <label key={name} className={tier === name ? "is-selected" : ""}>
            <input type="radio" name="fee-tier" checked={tier === name} onChange={() => setTier(name)} disabled={submit.busy} />
            {TIER_LABEL[name]}
          </label>
        ))}
      </fieldset>
      {!prepared && !loadError && <Spinner label="Estimating gas and fees on the network…" />}
      {loadError && <Notice tone="danger"><strong>This transaction cannot be sent.</strong> {loadError}</Notice>}
      {risky && prepared && (
        <label className="w3-check">
          <input type="checkbox" checked={acknowledged} onChange={(event) => setAcknowledged(event.target.checked)} />
          <span>I have checked the address and understand what this transaction allows.</span>
        </label>
      )}
      <ErrorText message={submit.error} />
      <div className="w3-actions">
        <button type="button" className="button-secondary" onClick={onCancel} disabled={submit.busy}>Reject</button>
        <button type="button" disabled={!prepared || submit.busy || (risky && !acknowledged)} onClick={() => prepared && void submit.run(() => onConfirm(prepared))}>
          {submit.busy ? <Spinner label="Signing and submitting…" /> : confirmLabel}
        </button>
      </div>
    </div>
  );
}
