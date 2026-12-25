from celery import shared_task


@shared_task
def run_commerce_task(task_id):
    from .orchestrator import run

    run(task_id)
