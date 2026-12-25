<p align="center"><img src="static/images/finova-logo.png" alt="Finova — AI-Powered Autonomous Wallet" width="420"></p>

# Finova — AI-Powered Autonomous Wallet

Finova is an AI-powered financial assistant and policy-controlled commerce workspace. It allows autonomous AI agents to research products, plan budgets, and prepare purchases while enforcing strict spending limits, balance reservations, and human authorization before any money moves.

> [!IMPORTANT]
> The **Web3 Wallet** is non-custodial: keys are created, encrypted and used only in the user's browser. The main USDT wallet's on-chain send and receive use Fireblocks custody on TON and Polygon, and stay off until Fireblocks is configured. Get legal and compliance review before enabling custody for real funds. Partner checkout remains unavailable until a production provider is configured.

## Production hardening

See [the production runbook](docs/PRODUCTION.md) for deployment, AI activation,
database integrity checks, backups, and remaining launch requirements.
`compose.yaml` is for development. `compose.production.yaml` and `Dockerfile.production`
provide Gunicorn, hashed static assets, secure cookies, SMTP, Redis throttling,
and startup validation of required secrets. The production image excludes test tools
and real environment files.

### Deploying on Railway

The production image installs the pinned Python dependencies and builds/tests the
Web3 front end during its Docker build. Railway needs separate PostgreSQL and Redis
services; SMTP is provided by an external email provider. The Web service should use
the repository root as its build context and `Dockerfile.production` as its Dockerfile
(`RAILWAY_DOCKERFILE_PATH=Dockerfile.production`). The image serves on Railway's
injected `PORT` and collects static assets on startup.

1. Push this repository to GitHub and create a Railway project from it. Add Railway
   PostgreSQL and Redis services, then generate a public domain for the Web service.
2. Set these Web service variables. Replace service names in Railway references if
   your database/cache services have different names:

   ```dotenv
   DJANGO_SETTINGS_MODULE=config.settings.production
   DJANGO_SECRET_KEY=<generate-a-unique-secret-of-at-least-50-characters>
   KYC_DATA_KEY=<base64-encoded-32-random-bytes>
   DJANGO_ALLOWED_HOSTS=${{RAILWAY_PUBLIC_DOMAIN}}
   DJANGO_CSRF_TRUSTED_ORIGINS=https://${{RAILWAY_PUBLIC_DOMAIN}}
   DJANGO_BEHIND_HTTPS_PROXY=True
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   REDIS_URL=${{Redis.REDIS_URL}}
   EMAIL_HOST=<your-smtp-host>
   EMAIL_PORT=587
   EMAIL_HOST_USER=<your-smtp-user>
   EMAIL_HOST_PASSWORD=<your-smtp-password>
   DEFAULT_FROM_EMAIL=Finova <no-reply@your-domain>
   WEB3_WALLET_ENABLED=False
   ```

   Generate secrets locally with:

   ```sh
   python -c "import secrets; print(secrets.token_urlsafe(64))"
   python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
   ```

   Keep both values private and stable. If using a custom domain, include it in
   `DJANGO_ALLOWED_HOSTS` and add its `https://` origin to
   `DJANGO_CSRF_TRUSTED_ORIGINS`. Enable `WEB3_WALLET_ENABLED` only after setting
   `ALCHEMY_API_KEY` and `REOWN_PROJECT_ID`.
3. Configure the Web service's pre-deploy command as
   `python manage.py migrate --noinput` and its health check path as `/health/`.
   Set its Dockerfile path to `Dockerfile.production`. Do not run migrations from
   every web replica at startup.
4. Add a separate Railway Worker service from the same repository and Dockerfile.
   Give it the same production variables, including the database and Redis references,
   and set its start command to
   `celery -A config worker --loglevel=WARNING --concurrency=2`. It does not need a
   public domain; set `DJANGO_ALLOWED_HOSTS=localhost` on that service because it
   does not receive web requests. The worker is required for queued research tasks.

Railway's Postgres URL is used directly, while its `REDIS_URL` configures both cache
throttling and the Celery broker. Set `POSTGRES_SSLMODE` only when your database
requires an explicit SSL mode. The production app refuses to start without a valid
database, Redis, SMTP configuration, and stable Django/KYC secrets. Create the first
administrator only after deployment using Railway's Web service shell:
`python manage.py createsuperuser`. Never enable real custody or checkout solely
because the app is deployed; follow the launch requirements in the production runbook.

Migrations add email uniqueness, financial constraints, indexes, and PostgreSQL triggers
that reject unbalanced or altered ledger entries. Users without KYC may browse;
activity is also checked in financial services and background workers.

## AI provider configuration

Saved, enabled OpenAI, Groq, Gemini, and allowlisted OpenAI-compatible providers can
serve assistant replies. Set `AI_PROVIDER_CONFIG_NAME` to the exact name saved in
Operations → AI providers, then restart web and worker. Credentials remain encrypted.
Without a selected provider, the guided assistant remains available. Failures show
an explicit guided-reply label. Replies are validated, advisory only, and limited to
two clarification questions per conversation, including after message deletion.
Configured research starts when sufficient requirements have been collected.

### Retained local LLM configuration

The local LLM integration is retained but disabled. These lines are intentionally commented so an administrator can restore the integration later without rebuilding it:

- `.env` lines 30–31: `OLLAMA_MODEL` and `OLLAMA_TIMEOUT_SECONDS`.
- `.env.example` lines 33–34: `OLLAMA_MODEL` and `OLLAMA_TIMEOUT_SECONDS`.
- `compose.yaml` lines 48–53 and 57: the Ollama service and its persistent volume.

`OLLAMA_ENABLED=False` is active in both files, and `config/settings/base.py` also defaults the flag to `False`. The deterministic assistant fallback remains available while the LLM is disabled.

Non-production funding, policy rehearsal, guard comparison, and placeholder checkout routes are not part of the runtime application.

---

## What is Finova? (For Everyone)

Modern AI assistants can write code, draft emails, and analyze data. But what happens when you ask an AI to buy something for you? Giving an autonomous agent direct access to a real credit card or bank account is risky.

Finova provides an approval-controlled workspace for agentic commerce:

- **Conversational Shopping**: Tell the assistant what you need (e.g., "Find lightweight running shoes under $15 in size 10"). The assistant searches the catalog, checks specifications, and prepares an exact proposal.
- **AgentGuard Spending Policies**: You set the rules. For example: "No single transaction above $50" and "Maximum $150 per day". The AI cannot bypass these limits.
- **Budget Projections**: Ask how much a complex task will cost (like building a 3D storefront sign or developing a web application). The assistant asks clarifying questions and creates a transparent, multi-tier budget estimate.
- **Human Confirmation**: The AI can never unilaterally spend your money. Every purchase requires your review of the exact terms, item price, and merchant details.
- **USDT Wallet**: Hold USDT, make free internal transfers to other users by transfer key, request payments, and review reservations and complete accounting history. External transfers are limited to TON and Polygon.
- **Asset Intelligence**: Review 30-day inflow/outflow, browse a dated money calendar, and check purchase affordability against a personal safety buffer.
- **Web3 Wallet (non-custodial)**: Create or import a wallet (12/24-word phrase or private key) on Ethereum, Polygon, BNB Chain, Arbitrum, OP Mainnet and Base. See native and ERC-20 balances live, send with gas estimation, receive by QR, scan QR codes, view history, connect dApps over WalletConnect, and use MetaMask accounts. Keys stay encrypted in your browser and can unlock with fingerprint or face where supported.
- **Administrator-reviewed KYC**: Users submit identity details from Profile with encrypted document numbers. Browsing remains available; financial and assistant activity requires administrator approval. Rejected users can correct and resubmit.

---

## User Workspace Experience

The application gives regular users a streamlined workspace divided into three primary destinations:

1. **AI Assistant**: A modern chat stream for discovery, interactive requirement clarifications, budget estimates, and purchase proposals. Includes an animated typing indicator, one-click action chips, and automated double-submission prevention.
2. **Wallet Overview**: Your central financial dashboard showing balances, active fund reservations, peer-to-peer transfers, money requests, and ledger links.
3. **Settings**: Profile configuration (display name, preferred currency, timezone) and security controls (password resets, account deletion).

### For Staff and Superadmins

- **Full Django Admin**: Direct access to all 10 registered domain models across the platform (Wallets, Ledgers, AgentTasks, Policies, Proposals, Orders, Conversations, and Audits).
- **Operations Console**: Dedicated tools for dispute resolution, AI provider keys (encrypted with AES-256-GCM), security audit logs, and system recovery.

---

## Technical Architecture

Finova is built as a Django 5 modular monolith designed for local deployment:

- **Web Framework**: Python 3.14 + Django 5.2
- **Database**: PostgreSQL 16 (with atomic double-entry ledger constraints)
- **Task Queue & Broker**: Celery 5.5 + Redis 7.4
- **Optional Local AI Engine**: Ollama integration is retained but disabled by default.
- **Frontend**: Responsive modern HTML5, CSS custom properties, and vanilla JS. The Web3 wallet is a React + TypeScript app in `frontend/` (viem, Reown WalletKit), built with Vite into `static/web3/`.
- **Security**: Deterministic policy verification, rate limiting, and encrypted credentials

---

## Mobile app (Android and iOS)

`mobile/` holds the Finova React Native app (Expo SDK 58). It talks to the versioned JSON API at `/api/v1/`, which uses short-lived bearer tokens with rotating refresh tokens instead of session cookies, and reuses the same services, KYC gating, rate limits and audit logging as the web app. Transfers, money request payments and withdrawals keep the web flow: review first, then device biometrics and password re-entry.

- Build, configuration and store release steps: [`mobile/README.md`](mobile/README.md)
- Endpoint reference: [`docs/MOBILE_API.md`](docs/MOBILE_API.md)

## Local Deployment Guide (For Technical Users)

Follow these steps to deploy and run the complete Finova stack on your local machine using Docker Compose.

### Prerequisites

- **Docker Desktop** (with Docker Compose enabled)
- **Git**
- Port `8000` available on your machine

---

### Step 1: Clone and Configure Environment

1. Open your terminal in the project directory:
   ```powershell
   git clone <repository-url> fintech
   cd fintech
   ```

2. Copy the sample environment file:
   ```powershell
   Copy-Item .env.example .env
   ```

3. Open `.env` in your editor and configure your local settings. At minimum, ensure these values are set:
   ```dotenv
   DJANGO_SETTINGS_MODULE=config.settings.local
   DJANGO_SECRET_KEY=insecure-local-dev-key-make-this-random
   DJANGO_DEBUG=True
   DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost

   DJANGO_SUPERUSER_EMAIL=admin@example.com
   DJANGO_SUPERUSER_PASSWORD=Change-Me-Local-Pass-9!

   POSTGRES_DB=agentwallet
   POSTGRES_USER=agentwallet
   POSTGRES_PASSWORD=agentwallet-local-pass
   POSTGRES_HOST=db
   POSTGRES_PORT=5432

   CELERY_BROKER_URL=redis://redis:6379/0
   OLLAMA_ENABLED=False
   # OLLAMA_BASE_URL=http://ollama:11434
   # OLLAMA_MODEL=qwen2.5:3b
   ```

4. Optional, for the Web3 wallet: add `ALCHEMY_API_KEY` (from dashboard.alchemy.com) and `REOWN_PROJECT_ID` (from dashboard.reown.com) to `.env`, then build the wallet front end (needs Node.js 22):
   ```powershell
   cd frontend
   npm ci
   npm run build
   cd ..
   ```
   Without the keys the wallet still creates and encrypts wallets, but shows that balances and WalletConnect are not configured.

---

### Step 2: Build and Start Containers

Start PostgreSQL, Redis, the Django web server, and the Celery worker:

```powershell
docker compose up --build -d
```

On first startup, the web container will automatically:
- Run all database migrations.
- Execute `ensure_superuser` to create or update the superadmin account configured in your `.env`.

---

### Step 3: Local AI Model (disabled by default)

This step is intentionally inactive. If the retained Ollama service is re-enabled later, download the local model with:

```powershell
docker compose exec ollama ollama pull qwen2.5:3b
```

> [!TIP]
> The command above only works after uncommenting the Ollama service and volume in `compose.yaml` and enabling the LLM flags documented above.

---

### Step 4: Seed the Partner Catalog

Populate the database with sample store items (shoes, hardware, electronics) so the AI assistant can match and propose real items:

```powershell
docker compose run --rm web python manage.py seed_catalog
```

---

### Step 5: Verify Application Health

Check that all containers are healthy:

```powershell
docker compose ps
```

Verify the health check endpoint:

```powershell
curl http://127.0.0.1:8000/health/
```

Expected response:
```json
{"status": "healthy", "database": "connected"}
```

---

### Step 6: Access the Application

Open your browser and navigate to:

- **App Web Interface**: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- **AI Assistant**: [http://127.0.0.1:8000/assistant/](http://127.0.0.1:8000/assistant/)
- **Wallet Overview**: [http://127.0.0.1:8000/dashboard/](http://127.0.0.1:8000/dashboard/)
- **Django Admin**: [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/)
- **Operations Hub**: [http://127.0.0.1:8000/operations/](http://127.0.0.1:8000/operations/)

#### Default Credentials
- **Email**: `admin@example.com` (or whatever was set in `DJANGO_SUPERUSER_EMAIL`)
- **Password**: `Change-Me-Local-Pass-9!` (or whatever was set in `DJANGO_SUPERUSER_PASSWORD`)

> [!NOTE]
> **Email Verification**: Finova uses Django's console email backend for local development. Verification links and password reset tokens are printed directly to the `web` container logs (`docker compose logs -f web`).

---

## Testing & Quality Suite

Run tests and security scans using the containerized environment:

```powershell
# Run automated tests
docker compose run --rm web pytest -q --ds=config.settings.test

# Run static code analysis (linter)
docker compose run --rm web ruff check .

# Run security AST audit
docker compose run --rm web bandit -q -r apps security config -x "*/migrations/*"

# Check dependencies for known vulnerabilities
docker compose run --rm web pip-audit -r requirements/base.txt
```

---

## Common Management Commands

```powershell
# View live application logs
docker compose logs -f web worker

# Access Django interactive shell
docker compose exec web python manage.py shell

# Restart the web application
docker compose restart web

# Stop all services (preserves database data)
docker compose down

# Complete reset (deletes database volume and stored records)
docker compose down -v
```

---

## Troubleshooting

- **Page returns `ERR_EMPTY_RESPONSE`**: Verify the `web` container is running with `docker compose ps`. If it stopped, run `docker compose logs web --tail 50` to inspect startup errors, then run `docker compose restart web`.
- **Port 8000 is occupied**: Stop any other local servers using port 8000 or change the host port in `compose.yaml` (e.g., `"127.0.0.1:8080:8000"`).
- **AI Assistant replies with deterministic fallback**: This is expected while `OLLAMA_ENABLED=False`. To restore the retained LLM integration, uncomment the documented Ollama configuration and service first.
- **Styles look unrefreshed**: Hard refresh your browser (`Ctrl + F5` or `Cmd + Shift + R`) to clear cached CSS/JS.
