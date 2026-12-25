from .models import AuditEvent


REDACTED_KEYS = {
    "password", "token", "secret", "api_key", "credential", "authorization",
    "cookie", "email", "document_number", "legal_name", "date_of_birth",
}


def redact_metadata(value, depth=0):
    if depth > 6:
        return "[truncated]"
    if isinstance(value, dict):
        return {
            str(key)[:80]: redact_metadata(item, depth + 1)
            for key, item in list(value.items())[:50]
            if not any(part in str(key).lower().replace("-", "_") for part in REDACTED_KEYS)
        }
    if isinstance(value, list):
        return [redact_metadata(item, depth + 1) for item in value[:50]]
    if isinstance(value, str):
        return value[:1000]
    return value


def record_event(*, actor, action, obj, outcome, reason_code="", metadata=None):
    safe_metadata = redact_metadata(metadata or {})
    return AuditEvent.objects.create(
        actor=actor,
        action=action,
        object_type=obj._meta.label_lower,
        object_id=str(obj.pk),
        outcome=outcome,
        reason_code=reason_code,
        metadata=safe_metadata,
    )

