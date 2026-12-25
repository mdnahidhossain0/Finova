# ADR-0004: Add a non-custodial EVM wallet that keeps keys in the browser

## Status

Accepted

## Date

2026-11-17

## Context

Users asked for a real Web3 wallet: create or import a wallet, hold native coins and
ERC-20 tokens on real networks, send and receive, connect to dApps through
WalletConnect, and work alongside MetaMask. The original scope (REQUIREMENTS §4.2)
excluded seed phrases, private keys and transaction signing because the platform must
never take custody of customer funds.

A wallet can meet the request without custody if every key is created, stored and
used only on the user's device, and the server never receives key material.

## Decision

Build the wallet as a browser application inside AgentWallet (`/web3/`):

- Keys are generated with the browser's CSPRNG (BIP-39, 12 or 24 words) and derived
  on the MetaMask-compatible path `m/44'/60'/0'/0/i`. Private keys can also be imported.
- Secrets are encrypted with AES-256-GCM under a random data key. The data key is
  wrapped by a password key (scrypt, N=2^17, r=8, p=1) and optionally by a key derived
  from a platform passkey through the WebAuthn PRF extension (biometric unlock). The
  vault lives in IndexedDB, in a database name derived from an HMAC of the user id.
- Transactions are signed in the browser. The server relays JSON-RPC to Alchemy through
  `/web3/rpc/<chain_id>/`, which allows only read methods, gas/fee queries and
  `eth_sendRawTransaction` of already-signed transactions. Every signing and account
  method is rejected. The provider API key stays on the server.
- Supported networks: Ethereum, OP Mainnet, BNB Smart Chain, Polygon, Base, Arbitrum One
  and the Sepolia testnet (`WEB3_TESTNETS_ENABLED`).
- WalletConnect (Reown WalletKit) runs in the browser and talks directly to the Reown
  relay; it is the only third-party origin the page may connect to.
- MetaMask and other EIP-6963 extensions can be connected as external accounts. They
  keep their keys and sign in their own confirmation window.
- Reading balances is available to every signed-in user. Broadcasting transactions
  and connecting dApps require approved KYC, matching the existing rule that browsing
  is open but financial activity needs approval.

## Consequences

- AgentWallet still holds no customer funds and no key material. Losing the recovery
  phrase and the browser vault means losing the funds; the UI states this before
  creation and before removal.
- The server can observe which public addresses a signed-in user queries and the signed
  transactions it relays. It stores none of them.
- Cross-site scripting on `/web3/` would expose an unlocked vault. The page allows only
  same-origin scripts, no `eval`, and only the WalletConnect relay as an outside
  connection. All front-end dependencies are pinned in a lockfile, audited in CI and
  served from this origin.
- The wallet's correctness depends on the RPC provider's answers. A malicious or
  compromised provider could misreport balances or history but cannot sign or redirect
  a transaction, because signing happens locally over transaction fields the user
  reviewed.

## Alternatives considered

- **Server-side or MPC custody.** Rejected: it would make AgentWallet a custodian, with
  licensing and security obligations outside this project.
- **Browser calls Alchemy directly.** Rejected: it exposes the API key to every visitor
  and widens the page's connection policy.
- **Encrypt the vault with the account login password.** Rejected: the server sees that
  password at sign-in, so it could decrypt a vault it obtained.
