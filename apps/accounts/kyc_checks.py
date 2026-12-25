"""Pluggable automated identity checks (face match, liveness).

No provider is configured yet, so submissions go to manual administrator review. To add a
vendor, implement `IdentityCheckProvider`, register it in PROVIDERS, and set
KYC_CHECK_PROVIDER to its name. Results are advisory: an administrator still approves or
rejects, so a provider outage never blocks or auto-approves anyone.
"""

import logging
from dataclasses import dataclass, field
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_event

from .models import IdentityCheck

logger = logging.getLogger(__name__)


@dataclass
class CheckResult:
    passed: bool
    score: Decimal | None = None
    reference: str = ""
    details: dict = field(default_factory=dict)


class IdentityCheckProvider:
    """Interface for a vendor adapter. `media` maps IdentityMedia.Kind to decrypted bytes."""

    name = ""

    def check(self, *, verification, media):  # pragma: no cover - interface
        raise NotImplementedError


PROVIDERS: dict[str, type[IdentityCheckProvider]] = {}


def configured_provider():
    name = getattr(settings, "KYC_CHECK_PROVIDER", "")
    provider = PROVIDERS.get(name)
    return provider() if provider else None


def queue_check(verification):
    """Start an automated check after the submission commits, when a provider is configured."""
    provider = configured_provider()
    if provider is None:
        return None
    check = IdentityCheck.objects.create(verification=verification, provider=provider.name)

    def dispatch():
        from .tasks import run_identity_check

        try:
            run_identity_check.apply_async(args=[check.pk], retry=False)
        except Exception:
            logger.warning("Could not queue identity check %s", check.pk)

    transaction.on_commit(dispatch)
    return check


def run_check(check_id):
    from .kyc_media import read

    check = IdentityCheck.objects.select_related("verification").get(pk=check_id)
    if check.status != IdentityCheck.Status.PENDING:
        return check
    provider = configured_provider()
    verification = check.verification
    try:
        if provider is None or provider.name != check.provider:
            raise RuntimeError("Provider is no longer configured.")
        media = {item.kind: read(item) for item in verification.media.filter(purged_at__isnull=True)}
        result = provider.check(verification=verification, media=media)
    except Exception as exc:
        logger.warning("Identity check %s failed: %s", check.pk, type(exc).__name__)
        check.status = IdentityCheck.Status.ERROR
        check.details = {"error": type(exc).__name__}
    else:
        check.status = IdentityCheck.Status.PASSED if result.passed else IdentityCheck.Status.FAILED
        check.score = result.score
        check.reference = result.reference[:120]
        check.details = result.details
    check.completed_at = timezone.now()
    check.save(update_fields=("status", "score", "reference", "details", "completed_at"))
    record_event(actor=None, action="kyc.check_completed", obj=check, outcome=check.status, metadata={"provider": check.provider})
    return check

