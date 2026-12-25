"""Recover withdrawals whose queue job or webhook was missed. Safe to run repeatedly."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.wallet.custody import submit_withdrawal, sync_transaction
from apps.wallet.fireblocks import FireblocksError
from apps.wallet.models import ChainWithdrawal


class Command(BaseCommand):
    help = "Submit stale pending withdrawals and refresh submitted ones from Fireblocks."

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(minutes=2)
        stale = ChainWithdrawal.objects.filter(updated_at__lt=cutoff)
        checked = failed = 0
        for item in stale.filter(status__in=(ChainWithdrawal.Status.PENDING, ChainWithdrawal.Status.SUBMITTED)):
            checked += 1
            try:
                if item.status == ChainWithdrawal.Status.PENDING:
                    submit_withdrawal(item.pk)
                else:
                    sync_transaction(item.provider_tx_id)
            except FireblocksError as exc:
                failed += 1
                self.stderr.write(f"{item.pk}: {exc}")
        review = ChainWithdrawal.objects.filter(status=ChainWithdrawal.Status.REVIEW).count()
        self.stdout.write(f"Checked {checked} withdrawal(s), {failed} could not be reached, {review} need review.")
