from celery import shared_task

from .custody import submit_withdrawal
from .fireblocks import FireblocksUnavailable


@shared_task(autoretry_for=(FireblocksUnavailable,), retry_backoff=True, max_retries=5)
def submit_chain_withdrawal(withdrawal_id):
    return submit_withdrawal(withdrawal_id).status
