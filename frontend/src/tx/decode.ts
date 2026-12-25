import { type Address, type Hex, decodeFunctionData, erc20Abi, maxUint256, parseAbi } from "viem";

const EXTRA_ABI = parseAbi([
  "function setApprovalForAll(address operator, bool approved)",
  "function increaseAllowance(address spender, uint256 addedValue)",
]);

export type DecodedCall =
  | { kind: "native-transfer" }
  | { kind: "contract-deploy" }
  | { kind: "erc20-transfer"; token: Address; to: Address; amount: bigint }
  | { kind: "erc20-approve"; token: Address; spender: Address; amount: bigint; unlimited: boolean }
  | { kind: "erc20-transfer-from"; token: Address; from: Address; to: Address; amount: bigint }
  | { kind: "approve-all"; collection: Address; operator: Address; approved: boolean }
  | { kind: "contract-call"; to: Address; selector: Hex };

/** Allowances at or above 2^255 are effectively "spend everything, forever". */
const UNLIMITED_THRESHOLD = maxUint256 / 2n;

/** Explains what a transaction will do, for the confirmation screen. */
export function decodeCall(to: Address | undefined | null, data: Hex | undefined): DecodedCall {
  if (!to) return { kind: "contract-deploy" };
  if (!data || data === "0x") return { kind: "native-transfer" };
  const selector = data.slice(0, 10) as Hex;
  try {
    const decoded = decodeFunctionData({ abi: erc20Abi, data });
    if (decoded.functionName === "transfer") {
      return { kind: "erc20-transfer", token: to, to: decoded.args[0], amount: decoded.args[1] };
    }
    if (decoded.functionName === "approve") {
      return { kind: "erc20-approve", token: to, spender: decoded.args[0], amount: decoded.args[1], unlimited: decoded.args[1] >= UNLIMITED_THRESHOLD };
    }
    if (decoded.functionName === "transferFrom") {
      return { kind: "erc20-transfer-from", token: to, from: decoded.args[0], to: decoded.args[1], amount: decoded.args[2] };
    }
  } catch {
    /* not an ERC-20 call */
  }
  try {
    const decoded = decodeFunctionData({ abi: EXTRA_ABI, data });
    if (decoded.functionName === "setApprovalForAll") {
      return { kind: "approve-all", collection: to, operator: decoded.args[0], approved: decoded.args[1] };
    }
    if (decoded.functionName === "increaseAllowance") {
      return { kind: "erc20-approve", token: to, spender: decoded.args[0], amount: decoded.args[1], unlimited: decoded.args[1] >= UNLIMITED_THRESHOLD };
    }
  } catch {
    /* unknown function */
  }
  return { kind: "contract-call", to, selector };
}

/** True when signing hands another address the ability to move the user's assets. */
export function grantsSpendingPower(call: DecodedCall): boolean {
  return (call.kind === "erc20-approve" && call.amount > 0n) || (call.kind === "approve-all" && call.approved);
}
