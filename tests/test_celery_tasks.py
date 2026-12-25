import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.agentguard.models import AgentTask
from apps.agentguard.tasks import execute_task


@pytest.mark.django_db
def test_worker_accepts_record_id_and_is_idempotent():
    owner = User.objects.create_user(email="owner@example.com", password="password", is_verified=True)
    worker = User.objects.create_user(email="worker@example.com", password="password", is_verified=True)
    task = AgentTask.objects.create(owner=owner, worker=worker, title="Mock task", deadline=timezone.now(), status=AgentTask.Status.READY)
    assert execute_task(str(task.id)) == AgentTask.Status.RUNNING
    assert execute_task(str(task.id)) == AgentTask.Status.RUNNING
