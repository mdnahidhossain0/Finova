from celery import shared_task
from django.core.exceptions import PermissionDenied
from django.db import transaction
from security.authorization import require_activity_access

from .models import AgentTask


@shared_task(autoretry_for=(RuntimeError,), retry_backoff=True, max_retries=3)
@transaction.atomic
def execute_task(task_id):
    task = AgentTask.objects.select_for_update().get(pk=task_id)
    try:
        require_activity_access(task.owner)
    except PermissionDenied:
        return task.status
    if task.status != AgentTask.Status.READY:
        return task.status
    task.status = AgentTask.Status.RUNNING
    task.save(update_fields=("status",))
    return task.status
