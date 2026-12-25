import { createContext, useCallback, useContext, useState, useSyncExternalStore } from "react";

import { describeError } from "../lib/errors";
import type { AppState, WalletController } from "../state/controller";

export const ControllerContext = createContext<WalletController | null>(null);

export function useController(): WalletController {
  const controller = useContext(ControllerContext);
  if (!controller) throw new Error("Wallet controller is not available.");
  return controller;
}

export function useAppState(): AppState {
  const controller = useController();
  return useSyncExternalStore(controller.subscribe, controller.getState);
}

export interface AsyncAction {
  busy: boolean;
  error: string | null;
  setError: (message: string | null) => void;
  run: <T>(task: () => Promise<T>) => Promise<T | undefined>;
}

/** Runs an async task with busy and error state, so every button reports failures in place. */
export function useAsyncAction(): AsyncAction {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = useCallback(async <T,>(task: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true);
    setError(null);
    try {
      return await task();
    } catch (caught) {
      setError(describeError(caught));
      return undefined;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, error, setError, run };
}
