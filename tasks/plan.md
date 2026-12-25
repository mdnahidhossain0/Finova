# AgentWallet Website Implementation Status

The server-rendered user and operations workspaces are implemented as vertical Django
slices over the existing service layer. Financial actions remain simulated, POST-only,
owner-scoped, idempotent where money moves, and subject to explicit human confirmation.

## Delivered

- Responsive workspace, dashboard, profile, password recovery, and pseudonymous deletion.
- Wallet balances/history, exact-email transfers, review, password confirmation, and audited issuance.
- Money request create/respond/cancel flows and mock shopping proposal/approval/checkout.
- AgentGuard task policies, acceptance criteria, artifacts, deterministic proposals, verification,
  conditional funding/release, and dispute opening.
- Permission-controlled operations pages for funding, disputes, security events, encrypted AI
  configuration, deterministic experiment reports, and recovery status.
- Artifact retention command plus backup and isolated recovery scripts.

## Remaining hardening

- Connect configured AI providers to the optional intent/advisory path through schema-validated adapters.
- Replace the compact experiment fixture with the full adversarial scenario corpus.
- Extend retention from task artifacts to every approved retention class and verify backup restore.
- Complete real-browser accessibility screenshots when the browser plugin runtime is repaired.

These items do not weaken ledger or authorization behavior; deterministic fallback remains authoritative.
