# Local Docker deployment

This guide runs AgentWallet as a local research environment with Docker Compose. All balances, orders, and payment flows are simulated; this configuration is not a production deployment.

## Prerequisites

- Docker Desktop with Docker Compose
- Ports `8000` available on the host
- A copy of this repository

## Configure the environment

From the repository root in PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and replace every `change-me` value. At minimum, configure:

```dotenv
DJANGO_SETTINGS_MODULE=config.settings.local
DJANGO_SECRET_KEY=<random-local-secret>
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
DJANGO_SUPERUSER_EMAIL=admin@example.com
DJANGO_SUPERUSER_PASSWORD=<strong-local-password>

POSTGRES_DB=agentwallet
POSTGRES_USER=agentwallet
POSTGRES_PASSWORD=<strong-local-database-password>
POSTGRES_HOST=db
POSTGRES_PORT=5432

REDIS_URL=redis://redis:6379/0
```

Provider credentials additionally require `AI_CREDENTIAL_KEYS` and `AI_CREDENTIAL_ACTIVE_KEY_VERSION`; see `.env.example`. Never commit `.env`.

## Start the application

Build and start PostgreSQL, Redis, Django, and the Celery worker:

```powershell
docker compose up --build -d
```

The web container automatically runs database migrations and creates or updates the configured superadmin. Seed the mock shopping catalog once:

```powershell
docker compose run --rm web python manage.py seed_catalog
```

Check container state and application health:

```powershell
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health/
```

The health response should report `healthy` and `connected`.

## Base address and access scope

The application is available at:

**http://127.0.0.1:8000/**

Docker binds port 8000 to `127.0.0.1`, so it is accessible only from the computer running Docker. It is not exposed to other devices on the LAN or to the internet. `http://localhost:8000/` also works with the supplied environment configuration.

## Application URLs

### Public and account URLs

| Purpose | URL | Access |
|---|---|---|
| Home | http://127.0.0.1:8000/ | Public; signed-in users are redirected to the dashboard |
| Health check | http://127.0.0.1:8000/health/ | Public |
| Register | http://127.0.0.1:8000/accounts/register/ | Public |
| Sign in | http://127.0.0.1:8000/accounts/login/ | Public |
| Password reset | http://127.0.0.1:8000/accounts/password-reset/ | Public |
| Account settings | http://127.0.0.1:8000/accounts/settings/ | Signed-in user |
| Delete account | http://127.0.0.1:8000/accounts/delete/ | Signed-in user |

Verification and password-reset confirmation links contain generated tokens and are printed to the web-container logs because local settings use Django's console email backend.

### User workspace URLs

| Purpose | URL |
|---|---|
| Dashboard | http://127.0.0.1:8000/dashboard/ |
| Wallet and ledger activity | http://127.0.0.1:8000/wallet/ |
| Send simulated funds | http://127.0.0.1:8000/transfers/new/ |
| Confirm current transfer draft | http://127.0.0.1:8000/transfers/confirm/ |
| Money requests | http://127.0.0.1:8000/money-requests/ |
| Create money request | http://127.0.0.1:8000/money-requests/new/ |
| Mock catalog | http://127.0.0.1:8000/shopping/search/ |
| Mock orders | http://127.0.0.1:8000/orders/ |
| AgentGuard tasks | http://127.0.0.1:8000/tasks/ |
| Create AgentGuard task | http://127.0.0.1:8000/tasks/new/ |
| Personal audit activity | http://127.0.0.1:8000/activity/ |

These pages require sign-in. Transfer confirmation also requires the current password.

### Administration and Operations URLs

| Purpose | URL | Access |
|---|---|---|
| Operations workspace | http://127.0.0.1:8000/operations/ | Staff; cards depend on Django permissions |
| Issue simulated funds | http://127.0.0.1:8000/operations/funding/ | `wallet.issue_simulated_funds` |
| Resolve disputes | http://127.0.0.1:8000/operations/disputes/ | `agentguard.resolve_dispute` |
| Security events | http://127.0.0.1:8000/operations/security/ | `audit.view_auditevent` |
| AI provider configuration | http://127.0.0.1:8000/operations/providers/ | Superadmin only |
| Security experiments | http://127.0.0.1:8000/operations/experiments/ | `audit.run_experiments` |
| Recovery status | http://127.0.0.1:8000/operations/recovery/ | `audit.view_recovery_status` |
| Django administration | http://127.0.0.1:8000/admin/ | Staff with Django admin access |

Django superadmins automatically satisfy every Django permission check in the custom Operations UI. Ordinary staff receive only directly assigned or group permissions.

### Record-specific URLs

The application generates these links after records exist:

- `/transfers/<transfer-id>/`
- `/money-requests/<request-id>/`
- `/proposals/<proposal-id>/`
- `/orders/<order-id>/`
- `/tasks/<task-id>/`

Use links from the relevant list page instead of constructing identifiers manually. Action URLs such as approvals, releases, disputes, and resolutions are POST-only where appropriate.

## Common commands

```powershell
# Follow application logs
docker compose logs -f web worker

# Apply migrations manually
docker compose run --rm web python manage.py migrate

# Re-run the idempotent superadmin setup
docker compose run --rm web python manage.py ensure_superuser

# Run verification
docker compose run --rm web pytest -q
docker compose run --rm web ruff check .

# Stop containers but retain PostgreSQL data
docker compose down

# Restart the stack
docker compose up -d
```

`docker compose down -v` deletes the PostgreSQL volume and all local application data. Use it only when a full reset is intended.

## Troubleshooting

- **Port 8000 is already in use:** stop the other local service or change the host side of `127.0.0.1:8000:8000` in `compose.yaml`.
- **Superadmin login fails:** verify both superuser variables in `.env`, then run `docker compose run --rm web python manage.py ensure_superuser`.
- **Registration or reset email is missing:** inspect `docker compose logs web`; local email messages are written to the console.
- **A page returns 403:** sign in with the superadmin or assign the listed Django permission to the staff user or one of their groups.
- **Database settings changed after first startup:** the existing PostgreSQL volume retains its original database credentials. Either restore the previous values or intentionally reset the volume.

