import { useEffect, useRef, useState } from "react";

import { useAppState, useController } from "./hooks";
import { CopyButton, Modal, Notice } from "./primitives";

export function ReceiveDialog({ onClose }: { onClose: () => void }) {
  const controller = useController();
  const state = useAppState();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [error, setError] = useState<string | null>(null);
  const account = controller.activeAccount;
  const chain = controller.registry.get(state.chainId);

  useEffect(() => {
    if (!account || !canvasRef.current) return;
    const canvas = canvasRef.current;
    let cancelled = false;
    import("qrcode")
      .then((qr) => (cancelled ? undefined : qr.toCanvas(canvas, account.address, { errorCorrectionLevel: "M", margin: 2, width: 232, color: { dark: "#000000", light: "#ffffff" } })))
      .catch(() => !cancelled && setError("The QR code could not be drawn. Copy the address instead."));
    return () => {
      cancelled = true;
    };
  }, [account]);

  if (!account) return null;
  return (
    <Modal title={`Receive on ${chain.name}`} onClose={onClose}>
      <div className="w3-receive">
        {error ? <Notice tone="warning">{error}</Notice> : <canvas ref={canvasRef} width={232} height={232} role="img" aria-label={`QR code for address ${account.address}`} />}
        <code className="w3-address w3-address-block">{account.address}</code>
        <CopyButton value={account.address} label="Copy address" className="" />
      </div>
      <Notice tone="warning">
        Send only <strong>{chain.nativeSymbol}</strong> and tokens on <strong>{chain.name}</strong> to this address when using this network. The same address works on every supported EVM network, but assets sent on a network this wallet does not list will not appear here.
      </Notice>
    </Modal>
  );
}
