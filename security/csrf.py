from django.middleware.csrf import CsrfViewMiddleware


class LocalCsrfViewMiddleware(CsrfViewMiddleware):
    def _origin_verified(self, request):
        if request.META.get("HTTP_ORIGIN") == "null":
            # Django still validates the CSRF cookie and submitted token afterward.
            return True
        return super()._origin_verified(request)
