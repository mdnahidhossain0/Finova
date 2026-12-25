from django.db import migrations


FORWARD = """
CREATE FUNCTION wallet_entry_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE posting_xid text;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'Ledger entries are immutable; post a correcting transaction'
            USING ERRCODE = '23514';
    END IF;
    SELECT xmin::text INTO posting_xid FROM wallet_ledgertransaction
        WHERE id = NEW.transaction_id FOR UPDATE;
    IF posting_xid IS DISTINCT FROM pg_current_xact_id()::text THEN
        RAISE EXCEPTION 'Entries must be added in the posting transaction'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER wallet_entry_immutable BEFORE INSERT OR UPDATE OR DELETE
ON wallet_ledgerentry FOR EACH ROW EXECUTE FUNCTION wallet_entry_append_only();

CREATE FUNCTION wallet_posting_balanced() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE posting_id uuid;
BEGIN
    IF TG_TABLE_NAME = 'wallet_ledgertransaction' THEN
        posting_id := NEW.id;
    ELSE
        posting_id := NEW.transaction_id;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM wallet_ledgerentry WHERE transaction_id = posting_id
        GROUP BY transaction_id
        HAVING count(*) >= 2
          AND count(DISTINCT currency) = 1
          AND sum(CASE WHEN direction = 'DEBIT' THEN amount_minor ELSE -amount_minor END) = 0
    ) OR EXISTS (
        SELECT 1 FROM wallet_ledgerentry e JOIN wallet_walletaccount a ON a.id = e.account_id
        WHERE e.transaction_id = posting_id AND e.currency <> a.currency
    ) THEN
        RAISE EXCEPTION 'Ledger posting must balance and match wallet currencies'
            USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END $$;

CREATE CONSTRAINT TRIGGER wallet_transaction_balance AFTER INSERT ON wallet_ledgertransaction
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION wallet_posting_balanced();
CREATE CONSTRAINT TRIGGER wallet_entries_balance AFTER INSERT ON wallet_ledgerentry
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION wallet_posting_balanced();

"""

REVERSE = """
DROP TRIGGER IF EXISTS wallet_entries_balance ON wallet_ledgerentry;
DROP TRIGGER IF EXISTS wallet_transaction_balance ON wallet_ledgertransaction;
DROP TRIGGER IF EXISTS wallet_entry_immutable ON wallet_ledgerentry;
DROP FUNCTION IF EXISTS wallet_posting_balanced();
DROP FUNCTION IF EXISTS wallet_entry_append_only();
"""


class Migration(migrations.Migration):
    dependencies = [("wallet", "0007_ledgerentry_entry_account_created_idx_and_more")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
