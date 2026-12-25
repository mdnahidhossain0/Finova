"""Reject oversized request bodies before Django spools them to disk.

DATA_UPLOAD_MAX_MEMORY_SIZE does not cover file uploads, so without this cap any signed-in
user could stream gigabytes into temporary files before form validation rejects them. The
largest legitimate request is a KYC submission (three photos up to 8 MB and a 30 MB video).
"""

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render

DEFAULT_MAX_REQUEST_BYTES = 64 * 1024 * 1024


class RequestSizeLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        limit = getattr(settings, "MAX_REQUEST_BYTES", DEFAULT_MAX_REQUEST_BYTES)
        try:
            length = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        if length > limit:
            message = "The request is too large."
            if request.path.startswith("/api/"):
                return JsonResponse({"error": {"code": "too_large", "message": message}}, status=413)
            return render(request, "errors/status.html", {"title": "Request too large", "message": message}, status=413)
        return self.get_response(request)
