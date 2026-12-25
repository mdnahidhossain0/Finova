from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.kyc_media import purge_expired as purge_expired_kyc_media
from apps.accounts.kyc_media import purge_orphans as purge_kyc_orphans
from apps.agentguard.models import ConditionalPayment, TaskArtifact
from apps.audit.models import OperationalRun
from apps.assistant.models import Conversation
from apps.research.models import ResearchSource


class Command(BaseCommand):
    help = "Apply retention: expired task artifacts, research evidence, old chats, and KYC media 30 days after review."

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(days=90)
        protected_tasks = ConditionalPayment.objects.filter(status=ConditionalPayment.Status.DISPUTED).values_list("task_id", flat=True)
        artifacts = TaskArtifact.objects.filter(created_at__lt=cutoff).exclude(task_id__in=protected_tasks)
        count = artifacts.count()
        for artifact in artifacts:
            if artifact.file:
                artifact.file.delete(save=False)
        artifacts.delete()
        research_cutoff = timezone.now() - timedelta(days=30)
        research_count = ResearchSource.objects.filter(created_at__lt=research_cutoff).update(evidence="")
        conversation_cutoff = timezone.now() - timedelta(days=365)
        conversation_count, _ = Conversation.objects.filter(created_at__lt=conversation_cutoff, status=Conversation.Status.COMPLETE).delete()
        # KYC photos and face videos: deleted 30 days after the review decision.
        kyc_media_count = purge_expired_kyc_media()
        kyc_orphan_count = purge_kyc_orphans()
        OperationalRun.objects.create(kind="RETENTION", status="PASSED", result={
            "artifacts_deleted": count,
            "research_evidence_cleared": research_count,
            "conversations_deleted": conversation_count,
            "kyc_media_deleted": kyc_media_count,
            "kyc_orphans_deleted": kyc_orphan_count,
        })
        self.stdout.write(self.style.SUCCESS(f"Retention completed; deleted {count} expired artifacts."))
