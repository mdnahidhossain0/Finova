import * as Device from 'expo-device';
import { Platform } from 'react-native';

import { ApiClient } from './client';
import type {
  ActivityEvent,
  BudgetEstimate,
  CatalogItem,
  Conversation,
  Country,
  ConversationDetail,
  CustodyOverview,
  Deposit,
  DeviceSession,
  Kyc,
  LedgerEntry,
  Meta,
  MoneyRequest,
  Page,
  PartnerApp,
  ProjectPlan,
  Proposal,
  SessionResponse,
  TaskDetail,
  TaskSummary,
  Transfer,
  TransferDraft,
  User,
  WalletOverview,
  Withdrawal,
  WithdrawalPreview,
} from './types';
import { clearTokens, loadTokens, saveTokens } from '../auth/tokenStore';
import { API_BASE_URL, APP_VERSION } from '../config';

let expiredListener: (() => void) | null = null;

export const api = new ApiClient({
  baseUrl: API_BASE_URL,
  appVersion: APP_VERSION,
  store: { load: loadTokens, save: saveTokens, clear: clearTokens },
  onSessionExpired: () => expiredListener?.(),
});

export function onSessionExpired(listener: (() => void) | null) {
  expiredListener = listener;
}

/** Model name only (for example "Pixel 8"): the user's own device name can contain their name. */
function deviceInfo() {
  return { device_name: Device.modelName ?? '', platform: Platform.OS === 'ios' || Platform.OS === 'android' ? Platform.OS : 'other' };
}

const v1 = (path: string) => `/api/v1/${path}`;

export const authApi = {
  meta: () => api.request<Meta>('GET', v1('meta/'), { auth: false }),
  countries: () => api.request<{ results: Country[] }>('GET', v1('countries/'), { auth: false }),
  login: (email: string, password: string) => api.post<SessionResponse>(v1('auth/login/'), { email, password, ...deviceInfo() }, false),
  register: (body: { name: string; email: string; password: string; password_confirm: string }) =>
    api.post<SessionResponse & { verification_email_sent: boolean }>(v1('auth/register/'), { ...body, ...deviceInfo() }, false),
  passwordReset: (email: string) => api.post<{ detail: string }>(v1('auth/password-reset/'), { email }, false),
  resendVerification: () => api.post<{ sent: boolean; already_verified: boolean }>(v1('auth/verify-email/')),
  logout: () => api.post<{ revoked: boolean }>(v1('auth/logout/')),
  sessions: () => api.get<{ results: DeviceSession[] }>(v1('auth/sessions/')),
  revokeSession: (id: string) => api.delete<{ revoked: boolean }>(v1(`auth/sessions/${encodeURIComponent(id)}/`)),
};

export const accountApi = {
  me: () => api.get<{ user: User }>(v1('me/')),
  updateProfile: (body: { name?: string; country?: string; timezone?: string }) => api.patch<{ user: User }>(v1('me/'), body),
  deleteAccount: (password: string) => api.post<{ deleted: boolean }>(v1('me/delete/'), { password, confirm: true }),
  kyc: () => api.get<{ kyc: Kyc; document_types: { value: string; label: string }[] }>(v1('kyc/')),
  /** Multipart: details plus document_front, document_back?, face_still and face_video files. */
  submitKyc: (form: FormData) => api.upload<{ kyc: Kyc }>(v1('kyc/'), form),
  activity: (page = 1) => api.get<Page<ActivityEvent>>(v1('activity/'), { page }),
};

export const walletApi = {
  overview: () => api.get<WalletOverview>(v1('wallet/')),
  ledger: (page = 1) => api.get<Page<LedgerEntry>>(v1('wallet/ledger/'), { page }),
  transfers: (page = 1) => api.get<Page<Transfer>>(v1('transfers/'), { page }),
  transfer: (id: string) => api.get<{ transfer: Transfer }>(v1(`transfers/${encodeURIComponent(id)}/`)),
  previewTransfer: (recipient_key: string, amount: string) => api.post<TransferDraft>(v1('transfers/preview/'), { recipient_key, amount }),
  confirmTransfer: (draft_token: string, password: string) => api.post<{ transfer: Transfer }>(v1('transfers/confirm/'), { draft_token, password }),
};

export const requestsApi = {
  list: (role: 'incoming' | 'outgoing' | 'all', page = 1) => api.get<Page<MoneyRequest>>(v1('money-requests/'), { role, page }),
  get: (id: string) => api.get<{ money_request: MoneyRequest }>(v1(`money-requests/${encodeURIComponent(id)}/`)),
  create: (payer_key: string, amount: string, note: string) =>
    api.post<{ money_request: MoneyRequest }>(v1('money-requests/'), { payer_key, amount, note }),
  accept: (id: string, password: string) => api.post<{ money_request: MoneyRequest }>(v1(`money-requests/${encodeURIComponent(id)}/accept/`), { password }),
  decline: (id: string) => api.post<{ money_request: MoneyRequest }>(v1(`money-requests/${encodeURIComponent(id)}/decline/`)),
  cancel: (id: string) => api.post<{ money_request: MoneyRequest }>(v1(`money-requests/${encodeURIComponent(id)}/cancel/`)),
};

export const custodyApi = {
  overview: () => api.get<CustodyOverview>(v1('custody/')),
  depositAddress: (network: string) => api.post<{ network: string; address: string; tag: string }>(v1('custody/deposit-address/'), { network }),
  deposits: (page = 1) => api.get<Page<Deposit>>(v1('custody/deposits/'), { page }),
  withdrawals: (page = 1) => api.get<Page<Withdrawal>>(v1('custody/withdrawals/'), { page }),
  withdrawal: (id: string) => api.get<{ withdrawal: Withdrawal }>(v1(`custody/withdrawals/${encodeURIComponent(id)}/`)),
  previewWithdrawal: (body: { network: string; destination: string; amount: string; confirm_network: boolean }) =>
    api.post<WithdrawalPreview>(v1('custody/withdrawals/preview/'), body),
  confirmWithdrawal: (draft_token: string, password: string) =>
    api.post<{ withdrawal: Withdrawal }>(v1('custody/withdrawals/confirm/'), { draft_token, password }),
};

export const assistantApi = {
  conversations: (starred?: '1' | '0', page = 1) => api.get<Page<Conversation>>(v1('assistant/conversations/'), { starred, page }),
  start: (content: string) => api.post<ConversationDetail>(v1('assistant/conversations/'), { content }),
  get: (id: string) => api.get<ConversationDetail>(v1(`assistant/conversations/${encodeURIComponent(id)}/`)),
  send: (id: string, content: string) => api.post<ConversationDetail>(v1(`assistant/conversations/${encodeURIComponent(id)}/messages/`), { content }),
  update: (id: string, body: { title?: string; starred?: boolean }) =>
    api.patch<ConversationDetail>(v1(`assistant/conversations/${encodeURIComponent(id)}/`), body),
  remove: (id: string) => api.delete<{ deleted: boolean }>(v1(`assistant/conversations/${encodeURIComponent(id)}/`)),
  deleteMessage: (id: string, messageId: number) =>
    api.delete<ConversationDetail>(v1(`assistant/conversations/${encodeURIComponent(id)}/messages/${messageId}/`)),
  research: (id: string) => api.post<{ started: boolean; detail: string }>(v1(`assistant/conversations/${encodeURIComponent(id)}/research/`)),
  fetchSource: (sourceId: string) => api.post<{ queued: boolean }>(v1(`assistant/sources/${encodeURIComponent(sourceId)}/fetch/`)),
  saveBudget: (id: string) => api.post<{ budget: BudgetEstimate }>(v1(`assistant/conversations/${encodeURIComponent(id)}/save-budget/`)),
  savePlan: (id: string) => api.post<{ plan: ProjectPlan }>(v1(`assistant/conversations/${encodeURIComponent(id)}/save-plan/`)),
  apps: () => api.get<{ results: PartnerApp[] }>(v1('assistant/apps/')),
  app: (slug: string) => api.get<{ app: PartnerApp; products: CatalogItem[] }>(v1(`assistant/apps/${encodeURIComponent(slug)}/`)),
};

export const budgetsApi = {
  budgets: (page = 1) => api.get<Page<BudgetEstimate>>(v1('budgets/'), { page }),
  budget: (id: string) => api.get<{ budget: BudgetEstimate }>(v1(`budgets/${encodeURIComponent(id)}/`)),
  plans: (page = 1) => api.get<Page<ProjectPlan>>(v1('plans/'), { page }),
  plan: (id: string) => api.get<{ plan: ProjectPlan }>(v1(`plans/${encodeURIComponent(id)}/`)),
};

export const shoppingApi = {
  search: (query: string, page = 1) => api.get<Page<CatalogItem>>(v1('shopping/search/'), { query, page }),
  propose: (itemId: number, quantity: number) => api.post<{ proposal: Proposal }>(v1(`shopping/items/${itemId}/proposal/`), { quantity }),
  proposals: (page = 1) => api.get<Page<Proposal>>(v1('shopping/proposals/'), { page }),
  proposal: (id: string) => api.get<{ proposal: Proposal }>(v1(`shopping/proposals/${encodeURIComponent(id)}/`)),
  approve: (id: string, fingerprint: string) => api.post<{ proposal: Proposal }>(v1(`shopping/proposals/${encodeURIComponent(id)}/approve/`), { fingerprint }),
};

export const tasksApi = {
  list: (role: 'all' | 'owner' | 'worker', page = 1) => api.get<Page<TaskSummary>>(v1('tasks/'), { role, page }),
  get: (id: string) => api.get<TaskDetail>(v1(`tasks/${encodeURIComponent(id)}/`)),
  create: (body: {
    worker_key: string;
    title: string;
    deadline: string;
    budget: string;
    allowed_tools: string;
    allowed_actions: string;
    acceptance_criteria: string;
  }) => api.post<TaskDetail>(v1('tasks/'), body),
  submit: (id: string, text: string) => api.post<TaskDetail>(v1(`tasks/${encodeURIComponent(id)}/submit/`), { text }),
  verify: (id: string, verdict: 'PASS' | 'FAIL' | 'INCONCLUSIVE', notes: string) =>
    api.post<TaskDetail>(v1(`tasks/${encodeURIComponent(id)}/verify/`), { verdict, notes }),
  fund: (id: string, amount: string, password: string) => api.post<TaskDetail>(v1(`tasks/${encodeURIComponent(id)}/fund/`), { amount, password }),
  release: (id: string, password: string) => api.post<TaskDetail>(v1(`tasks/${encodeURIComponent(id)}/release/`), { password }),
  dispute: (id: string, reason: string) => api.post<TaskDetail>(v1(`tasks/${encodeURIComponent(id)}/dispute/`), { reason }),
};
