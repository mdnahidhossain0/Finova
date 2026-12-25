from django.db import migrations


COMMON_START = """
CREATE OR REPLACE FUNCTION wallet_posting_balanced() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE posting_id uuid;
"""

SINGLE_CURRENCY_FAILS = """
    NOT EXISTS (
        SELECT 1 FROM wallet_ledgerentry WHERE transaction_id = posting_id
        GROUP BY transaction_id
        HAVING count(*) >= 2 AND count(DISTINCT currency) = 1
          AND sum(CASE WHEN direction = 'DEBIT' THEN amount_minor ELSE -amount_minor END) = 0
    )
"""

COMMON_END = """
    OR EXISTS (
        SELECT 1 FROM wallet_ledgerentry e JOIN wallet_walletaccount a ON a.id = e.account_id
        WHERE e.transaction_id = posting_id AND e.currency <> a.currency
    ) THEN
        RAISE EXCEPTION 'Ledger posting must balance and match wallet currencies' USING ERRCODE = '23514';
    END IF;
    UPDATE wallet_ledgertransaction SET sealed = true WHERE id = posting_id AND NOT sealed;
    RETURN NULL;
END $$;
"""

SELECT_POSTING = """
BEGIN
    IF TG_TABLE_NAME = 'wallet_ledgertransaction' THEN
        posting_id := NEW.id;
    ELSE
        posting_id := NEW.transaction_id;
    END IF;
"""

# A conversion is exactly one USD debit and one equal USDT credit for the same owner.
FORWARD = (
    COMMON_START
    + "DECLARE posting_type text;"
    + SELECT_POSTING
    + """
    SELECT transaction_type INTO posting_type FROM wallet_ledgertransaction WHERE id = posting_id;
    IF (
        posting_type = 'USD_USDT_CONVERSION' AND (
            (SELECT count(*) FROM wallet_ledgerentry WHERE transaction_id = posting_id) <> 2
            OR NOT EXISTS (
                SELECT 1 FROM wallet_ledgerentry debit
                JOIN wallet_ledgerentry credit ON credit.transaction_id = debit.transaction_id
                JOIN wallet_walletaccount debit_account ON debit_account.id = debit.account_id
                JOIN wallet_walletaccount credit_account ON credit_account.id = credit.account_id
                WHERE debit.transaction_id = posting_id
                  AND debit.direction = 'DEBIT' AND debit.currency = 'USD'
                  AND credit.direction = 'CREDIT' AND credit.currency = 'USDT'
                  AND debit.amount_minor = credit.amount_minor
                  AND debit_account.owner_id = credit_account.owner_id
            )
        )
    ) OR (
        posting_type IS DISTINCT FROM 'USD_USDT_CONVERSION' AND
"""
    + SINGLE_CURRENCY_FAILS
    + ")"
    + COMMON_END
)

REVERSE = COMMON_START + SELECT_POSTING + "    IF" + SINGLE_CURRENCY_FAILS + COMMON_END


class Migration(migrations.Migration):
    dependencies = [("wallet", "0010_usdt_wallet_asset")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
