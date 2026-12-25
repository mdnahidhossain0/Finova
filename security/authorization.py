def has_explicit_permission(user, permission):
    return user.has_perm(permission)


def require_activity_access(user, *, verified_email=False):
    """Re-read account/KYC state at service and background-job boundaries."""
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.core.exceptions import PermissionDenied
    from apps.accounts.models import IdentityVerification

    current = get_user_model().objects.filter(pk=user.pk, is_active=True).first()
    if current is None:
        raise PermissionDenied("An active account is required.")
    if verified_email and not current.is_verified:
        raise PermissionDenied("Email verification is required.")
    if settings.KYC_ENFORCEMENT_ENABLED and not current.is_staff:
        if not IdentityVerification.objects.filter(user=current, status=IdentityVerification.Status.APPROVED).exists():
            raise PermissionDenied("KYC approval is required before performing this activity.")
