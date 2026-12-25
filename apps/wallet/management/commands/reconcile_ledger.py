"""Read-only financial integrity check, suitable for a scheduled operations job."""

from django.core.management.base import BaseCommand, CommandError
from django.db import connection


class Command(BaseCommand):
    help = "Check ledger balance, currency matching, and wallet reserve invariants. Never repairs balances."

    def handle(self, *args, **options):
        checks = {
            "unbalanced_postings": """
                SELECT count(*) FROM (
                  SELECT t.id FROM wallet_ledgertransaction t
                  LEFT JOIN wallet_ledgerentry e ON e.transaction_id = t.id
                  GROUP BY t.id
                  HAVING count(e.id) < 2
                    OR count(DISTINCT e.currency) <> CASE
                      WHEN t.transaction_type = 'USD_USDT_CONVERSION' THEN 2 ELSE 1 END
                    OR coalesce(sum(CASE WHEN e.direction = 'DEBIT' THEN e.amount_minor ELSE -e.amount_minor END), 0) <> 0
                ) failures
            """,
            "currency_mismatches": """
                SELECT count(*) FROM wallet_ledgerentry e
                JOIN wallet_walletaccount a ON a.id = e.account_id WHERE e.currency <> a.currency
            """,
            "invalid_wallets": """
                SELECT count(*) FROM wallet_walletaccount
                WHERE reserved_minor < 0
                   OR (NOT is_system AND (balance_minor < 0 OR reserved_minor > balance_minor))
            """,
            "wallet_projection_mismatches": """
                SELECT count(*) FROM (
                  SELECT a.id FROM wallet_walletaccount a
                  LEFT JOIN wallet_ledgerentry e ON e.account_id = a.id
                  GROUP BY a.id, a.balance_minor
                  HAVING a.balance_minor <> coalesce(sum(
                    CASE WHEN e.direction = 'CREDIT' THEN e.amount_minor ELSE -e.amount_minor END
                  ), 0)
                ) failures
            """,
        }
        failures = {}
        with connection.cursor() as cursor:
            for name, query in checks.items():
                cursor.execute(query)
                failures[name] = cursor.fetchone()[0]
        if any(failures.values()):
            raise CommandError(f"Ledger integrity check failed: {failures}")
        self.stdout.write(self.style.SUCCESS("Ledger balance, wallet projections, currencies and reserves are valid."))
