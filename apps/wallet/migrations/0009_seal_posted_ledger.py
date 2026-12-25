from django.db import migrations, models


FORWARD = """
DROP TRIGGER IF EXISTS wallet_posting_immutable ON wallet_ledgertransaction;
DROP FUNCTION IF EXISTS wallet_transaction_immutable();
DROP TRIGGER IF EXISTS wallet_entries_balance ON wallet_ledgerentry;
DROP TRIGGER IF EXISTS wallet_transaction_balance ON wallet_ledgertransaction;
DROP TRIGGER IF EXISTS wallet_entry_immutable ON wallet_ledgerentry;
DROP FUNCTION IF EXISTS wallet_posting_balanced();
DROP FUNCTION IF EXISTS wallet_entry_append_only();

UPDATE wallet_ledgertransaction SET sealed = true;

CREATE FUNCTION wallet_entry_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE posting_sealed boolean;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'Ledger entries are immutable; post a correcting transaction' USING ERRCODE = '23514';
    END IF;
    SELECT sealed INTO posting_sealed FROM wallet_ledgertransaction
        WHERE id = NEW.transaction_id FOR UPDATE;
    IF posting_sealed IS DISTINCT FROM false THEN
        RAISE EXCEPTION 'Entries must be added in the posting transaction' USING ERRCODE = '23514';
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
        HAVING count(*) >= 2 AND count(DISTINCT currency) = 1
          AND sum(CASE WHEN direction = 'DEBIT' THEN amount_minor ELSE -amount_minor END) = 0
    ) OR EXISTS (
        SELECT 1 FROM wallet_ledgerentry e JOIN wallet_walletaccount a ON a.id = e.account_id
        WHERE e.transaction_id = posting_id AND e.currency <> a.currency
    ) THEN
        RAISE EXCEPTION 'Ledger posting must balance and match wallet currencies' USING ERRCODE = '23514';
    END IF;
    UPDATE wallet_ledgertransaction SET sealed = true WHERE id = posting_id AND NOT sealed;
    RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER wallet_transaction_balance AFTER INSERT ON wallet_ledgertransaction
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION wallet_posting_balanced();
CREATE CONSTRAINT TRIGGER wallet_entries_balance AFTER INSERT ON wallet_ledgerentry
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION wallet_posting_balanced();

CREATE FUNCTION wallet_transaction_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.sealed THEN
        RAISE EXCEPTION 'Posted ledger transactions are immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER wallet_posting_immutable BEFORE UPDATE OR DELETE ON wallet_ledgertransaction
FOR EACH ROW EXECUTE FUNCTION wallet_transaction_immutable();
"""


def restore_previous_guards(apps, schema_editor):
    from importlib import import_module
    previous = import_module("apps.wallet.migrations.0008_ledger_integrity_guards")
    schema_editor.execute("DROP TRIGGER wallet_posting_immutable ON wallet_ledgertransaction")
    schema_editor.execute("DROP FUNCTION wallet_transaction_immutable()")
    schema_editor.execute(previous.REVERSE)
    schema_editor.execute(previous.FORWARD)


def install_guards(apps, schema_editor):
    schema_editor.execute(FORWARD)


class Migration(migrations.Migration):
    dependencies = [("wallet", "0008_ledger_integrity_guards")]
    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunSQL(
                "ALTER TABLE wallet_ledgertransaction ADD COLUMN IF NOT EXISTS sealed boolean NOT NULL DEFAULT false; ALTER TABLE wallet_ledgertransaction ALTER COLUMN sealed DROP DEFAULT;",
                "ALTER TABLE wallet_ledgertransaction DROP COLUMN sealed;",
            )],
            state_operations=[migrations.AddField(model_name="ledgertransaction", name="sealed", field=models.BooleanField(default=False, editable=False))],
        ),
        migrations.RunPython(install_guards, restore_previous_guards),
    ]
