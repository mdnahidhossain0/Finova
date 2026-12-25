import { type FormEvent, useEffect, useRef, useState } from "react";

import { type ScanResult, parseScanned } from "../scan/parse";
import { Modal, Notice } from "./primitives";

interface Detector {
  detect(source: CanvasImageSource): Promise<Array<{ rawValue: string }>>;
}

/** Camera QR scanner with a paste fallback. Uses the browser's BarcodeDetector when present, otherwise jsQR. */
export function ScanDialog({ title, accept, onResult, onClose }: { title: string; accept: Array<ScanResult["type"]>; onResult: (result: ScanResult) => void; onClose: () => void }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [pasted, setPasted] = useState("");
  const handled = useRef(false);

  const handle = (text: string): boolean => {
    const result = parseScanned(text);
    if (result.type === "unknown") {
      setMessage(result.reason);
      return false;
    }
    if (!accept.includes(result.type)) {
      setMessage(result.type === "walletconnect" ? "This is a WalletConnect code. Use “Connect an app” to scan it." : "This code is an address, not a WalletConnect code.");
      return false;
    }
    handled.current = true;
    onResult(result);
    return true;
  };

  useEffect(() => {
    let stream: MediaStream | null = null;
    let stopped = false;
    let timer: number | null = null;

    const start = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        setCameraError("This browser cannot access a camera here. Paste the code instead.");
        return;
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
      } catch (error) {
        const name = error instanceof DOMException ? error.name : "";
        setCameraError(
          name === "NotAllowedError" ? "Camera permission was denied. Allow it in the browser's site settings, or paste the code instead."
            : name === "NotFoundError" ? "No camera was found on this device. Paste the code instead."
            : "The camera could not be started. Paste the code instead.",
        );
        return;
      }
      const video = videoRef.current;
      if (stopped || !video) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      video.srcObject = stream;
      await video.play().catch(() => undefined);

      const Native = (window as unknown as { BarcodeDetector?: new (options: { formats: string[] }) => Detector }).BarcodeDetector;
      let detector: Detector | null = null;
      try {
        detector = Native ? new Native({ formats: ["qr_code"] }) : null;
      } catch {
        detector = null;
      }
      const jsQR = detector ? null : (await import("jsqr")).default;
      const canvas = document.createElement("canvas");
      const context = canvas.getContext("2d", { willReadFrequently: true });

      const tick = async () => {
        if (stopped || handled.current) return;
        try {
          if (video.readyState >= 2 && video.videoWidth > 0) {
            let text: string | undefined;
            if (detector) {
              text = (await detector.detect(video))[0]?.rawValue;
            } else if (jsQR && context) {
              const scale = Math.min(1, 640 / video.videoWidth);
              canvas.width = Math.round(video.videoWidth * scale);
              canvas.height = Math.round(video.videoHeight * scale);
              context.drawImage(video, 0, 0, canvas.width, canvas.height);
              const image = context.getImageData(0, 0, canvas.width, canvas.height);
              text = jsQR(image.data, image.width, image.height)?.data;
            }
            if (text && handle(text)) return;
          }
        } catch {
          /* a failed frame is retried on the next tick */
        }
        timer = window.setTimeout(() => void tick(), 200);
      };
      void tick();
    };
    void start();

    return () => {
      stopped = true;
      if (timer !== null) window.clearTimeout(timer);
      stream?.getTracks().forEach((track) => track.stop());
    };
    // The scanner starts once per dialog.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const submitPaste = (event: FormEvent) => {
    event.preventDefault();
    handle(pasted);
  };

  return (
    <Modal title={title} onClose={onClose}>
      {cameraError ? <Notice tone="warning">{cameraError}</Notice> : (
        <div className="w3-scanner">
          <video ref={videoRef} muted playsInline aria-label="Camera preview" />
          <span className="w3-scanner-frame" aria-hidden="true" />
        </div>
      )}
      {message && <Notice tone="danger">{message}</Notice>}
      <form onSubmit={submitPaste} className="w3-form" method="get">
        <label htmlFor="w3-scan-paste">Or paste the code</label>
        <div className="w3-inline">
          <input id="w3-scan-paste" value={pasted} onChange={(event) => setPasted(event.target.value)} autoComplete="off" spellCheck={false} placeholder={accept.includes("walletconnect") ? "wc:…" : "0x… or ethereum:…"} />
          <button type="submit" disabled={!pasted.trim()}>Use</button>
        </div>
      </form>
    </Modal>
  );
}
