from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from .models import ResearchSource
from .tasks import fetch_source


@login_required
@require_POST
def fetch(request, source_id):
    source = get_object_or_404(
        ResearchSource,
        pk=source_id,
        owner=request.user,
        conversation__isnull=False,
        conversation__deleted_at__isnull=True,
    )
    fetch_source.delay(str(source.pk))
    return redirect("assistant:detail", conversation_id=source.conversation_id)

