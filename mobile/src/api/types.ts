export type Money = { minor: number; currency: string; display: string };

export type Party = { name: string; transfer_key: string };

export type KycStatus = 'NOT_SUBMITTED' | 'PENDING' | 'APPROVED' | 'REJECTED';

export type Kyc = {
  status: KycStatus;
  approved: boolean;
  enforced: boolean;
  can_submit: boolean;
  rejection_reason: string;
  document_type: string;
  document_last4: string;
  submitted_at: string | null;
  reviewed_at: string | null;
};

/** Rate for "about X locally" estimates. Balances and payments stay in USD/USDT. */
export type LocalCurrency = {
  currency: string;
  per_usd: string;
  digits: number;
  updated_at: string;
  attribution: { text: string; url: string };
};

export type Country = { code: string; name: string; currency: string };

export type User = {
  email: string;
  name: string;
  public_name: string;
  transfer_key: string;
  is_verified: boolean;
  country: string;
  country_name: string;
  local_currency: LocalCurrency | null;
  timezone: string;
  kyc: Kyc;
  can_move_money: boolean;
};

export type TokenPayload = {
  access_token: string;
  access_expires_at: string;
  refresh_token: string;
  refresh_expires_at: string;
  token_type: 'Bearer';
  session_id: string;
};

export type SessionResponse = { tokens: TokenPayload; user: User };

export type Page<T> = {
  results: T[];
  page: number;
  page_size: number;
  total_pages: number;
  total: number;
  has_next: boolean;
};

export type Limit = {
  currency: string;
  daily_limit: Money | null;
  sent_today: Money;
  remaining: Money | null;
};

export type WalletOverview = {
  wallet: { currency: string; balance: Money; reserved: Money; available: Money; is_active: boolean };
  legacy_wallets: { currency: string; balance: Money; usd_equivalent: Money | null }[];
  transfer_limit: Limit;
  custody_networks: string[];
};

export type LedgerEntry = {
  id: number;
  direction: 'DEBIT' | 'CREDIT';
  amount: Money;
  transaction_type: string;
  status: string;
  created_at: string;
};

export type Transfer = {
  id: string;
  direction: 'IN' | 'OUT';
  amount: Money;
  status: string;
  sender: Party;
  recipient: Party;
  counterparty: Party;
  created_at: string;
};

export type TransferDraft = {
  draft_token: string;
  expires_at: string;
  recipient: Party;
  amount: Money;
  available: Money;
  transfer_limit: Limit;
  requires_password: boolean;
};

export type MoneyRequest = {
  id: string;
  role: 'REQUESTER' | 'PAYER';
  requester: Party;
  payer: Party;
  amount: Money;
  note: string;
  status: 'PENDING' | 'ACCEPTED' | 'DECLINED' | 'CANCELLED';
  expires_at: string;
  created_at: string;
  responded_at: string | null;
  transfer_id: string | null;
  can_respond: boolean;
  can_cancel: boolean;
};

export type CustodyNetwork = {
  code: 'TON' | 'POLYGON';
  name: string;
  token_standard: string;
  address_format: string;
  fee_estimate: string;
  token_contract: string;
  warning: string;
  ready: boolean;
  deposit_address: { address: string; tag: string } | null;
};

export type CustodyOverview = {
  enabled: boolean;
  networks: CustodyNetwork[];
  withdrawal_fee: Money;
  minimum_withdrawal: Money;
  minimum_deposit: Money;
  fees_checked: string;
};

export type Finding = { severity: string; title: string; detail: string };
export type Check = { state: string; label: string; detail: string };

export type WithdrawalPreview = {
  custody_ready: boolean;
  assessment: { status: 'PASS' | 'REVIEW' | 'BLOCKED' | string; findings: Finding[]; checks?: Check[]; [key: string]: unknown };
  amount: Money;
  fee: Money;
  total: Money;
  available: Money;
  draft_token: string | null;
  expires_at: string | null;
  requires_password: boolean;
};

export type Withdrawal = {
  id: string;
  network: string;
  destination: string;
  amount: Money;
  fee: Money;
  total: Money;
  status: string;
  status_label: string;
  tx_hash: string;
  failure_reason: string;
  created_at: string;
  updated_at: string;
};

export type Deposit = {
  id: string;
  network: string;
  amount: string;
  credited: Money;
  status: string;
  status_label: string;
  tx_hash: string;
  created_at: string;
};

export type ActivityEvent = { id: string; action: string; outcome: string; reason_code: string; created_at: string };

export type DeviceSession = {
  id: string;
  device_name: string;
  platform: string;
  created_at: string;
  last_used_at: string | null;
  current: boolean;
};

export type Meta = { api_version: string; min_app_version: string; kyc_enforced: boolean; custody_networks: string[] };

// Assistant, budgets, plans, shopping and tasks

export type Conversation = {
  id: string;
  title: string;
  intent: string;
  status: 'ACTIVE' | 'WAITING' | 'COMPLETE' | 'FAILED';
  starred: boolean;
  starred_at: string | null;
  created_at: string;
  updated_at: string;
};

export type ChatMessage = {
  id: number;
  role: 'USER' | 'ASSISTANT' | 'SYSTEM';
  content: string;
  deleted: boolean;
  mode: 'guided' | 'connected' | 'unavailable' | null;
  proposed_action: string | null;
  created_at: string;
};

export type ResearchSource = {
  id: string;
  title: string;
  url: string;
  snippet: string;
  evidence: string;
  status: 'DISCOVERED' | 'FETCHED' | 'VERIFIED' | 'UNAVAILABLE';
  observed_at: string;
};

export type ConversationDetail = { conversation: Conversation; messages: ChatMessage[]; sources: ResearchSource[] };

export type BudgetEstimate = {
  id: string;
  title: string;
  version: number;
  currency: string;
  confidence: 'INSUFFICIENT' | 'LOW' | 'MEDIUM' | 'HIGH';
  low: Money | null;
  typical: Money | null;
  high: Money | null;
  created_at: string;
  scope_summary?: string;
  line_items?: string[];
  assumptions?: string[];
  exclusions?: string[];
  sources?: { title: string; url: string }[];
};

export type ProjectPlan = {
  id: string;
  title: string;
  created_at: string;
  summary?: string;
  requirements?: string[];
  deliverables?: string[];
  dependencies?: string[];
  risks?: string[];
  next_actions?: string[];
};

export type CatalogItem = {
  id: number;
  sku: string;
  seller: string;
  title: string;
  variant: string;
  price: Money;
  in_stock: boolean;
  observed_at: string;
  source_url: string;
};

export type Proposal = {
  id: string;
  status: 'PENDING' | 'APPROVED' | 'CONSUMED';
  title: string;
  seller: string;
  variant: string;
  quantity: number;
  unit_price: Money;
  total: Money;
  observed_at: string;
  fingerprint: string;
  expires_at: string;
  approved_at: string | null;
  checkout_available: boolean;
};

export type PartnerApp = { slug: string; name: string; description: string; category: string; purchase_enabled: boolean };

export type TaskSummary = {
  id: string;
  title: string;
  status: string;
  role: 'OWNER' | 'WORKER';
  owner: Party;
  worker: Party;
  deadline: string;
  created_at: string;
};

export type TaskDetail = {
  task: TaskSummary;
  policy: { version: number; budget: Money; allowed_tools: string[]; allowed_actions: string[] } | null;
  criteria: { description: string; required: boolean }[];
  artifacts: { id: string; text: string; file_name: string; sha256: string; created_at: string }[];
  verification: { verdict: string; notes: string; created_at: string } | null;
  payment: { amount: Money; status: string; dispute_reason: string; created_at: string } | null;
  can: { submit: boolean; verify: boolean; fund: boolean; release: boolean; dispute: boolean };
  activity: ActivityEvent[];
};
