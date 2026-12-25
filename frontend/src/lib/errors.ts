import { BaseError, ContractFunctionRevertedError, HttpRequestError, InsufficientFundsError, UserRejectedRequestError } from "viem";

export class WalletError extends Error {
  constructor(
    message: string,
    readonly code?: string,
  ) {
    super(message);
    this.name = "WalletError";
  }
}

interface RelayErrorBody {
  code?: string;
  message?: string;
}

function relayError(error: HttpRequestError): RelayErrorBody | null {
  try {
    const parsed = JSON.parse(error.details) as RelayErrorBody;
    return typeof parsed?.message === "string" ? parsed : null;
  } catch {
    return null;
  }
}

/** Error code from the wallet relay (for example "kyc_required"), if this error came from it. */
export function relayErrorCode(error: unknown): string | undefined {
  if (error instanceof WalletError) return error.code;
  if (error instanceof BaseError) {
    const http = error.walk((cause) => cause instanceof HttpRequestError);
    if (http instanceof HttpRequestError) return relayError(http)?.code;
  }
  return undefined;
}

/** A sentence a person can act on. Never returns raw stack traces or provider URLs. */
export function describeError(error: unknown): string {
  if (error instanceof WalletError) return error.message;
  if (error instanceof BaseError) {
    const http = error.walk((cause) => cause instanceof HttpRequestError);
    if (http instanceof HttpRequestError) {
      const relay = relayError(http);
      if (relay?.message) return relay.message;
      if (http.status === 429) return "Too many requests. Wait a moment and try again.";
      if (http.status === 401 || http.status === 403) return "Your session expired. Reload the page and sign in again.";
      return "The network request failed. Check your connection and try again.";
    }
    if (error.walk((cause) => cause instanceof UserRejectedRequestError)) return "The request was rejected in the wallet.";
    if (error.walk((cause) => cause instanceof InsufficientFundsError)) {
      return "This account does not have enough of the network's native coin to cover the amount plus the network fee.";
    }
    const revert = error.walk((cause) => cause instanceof ContractFunctionRevertedError);
    if (revert instanceof ContractFunctionRevertedError) {
      return `The contract rejected this transaction${revert.reason ? `: ${revert.reason}` : "."}`;
    }
    return error.shortMessage || "The blockchain request failed.";
  }
  if (error instanceof DOMException && error.name === "NotAllowedError") return "The request was cancelled or not allowed by the browser.";
  if (error instanceof Error && error.message) return error.message;
  if (typeof error === "object" && error !== null && "message" in error && typeof (error as { message: unknown }).message === "string") {
    return (error as { message: string }).message;
  }
  return "Something went wrong. Please try again.";
}
