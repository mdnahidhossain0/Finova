from celery import shared_task


@shared_task(ignore_result=True)
def run_identity_check(check_id):
    from .kyc_checks import run_check

    run_check(check_id)
