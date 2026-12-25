from django.contrib.auth.models import AnonymousUser

API_PREFIX = "/api/"


class ApiTokenAuthenticationMiddleware:
    """Authenticate `/api/` requests by bearer token only.

    Session cookies are ignored on API paths, so the CSRF exemption on API views
    cannot be abused by a browser that holds a web session. Runs after Django's
    AuthenticationMiddleware and before rate limiting and KYC gating, so those
    middlewares see the token's user.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(API_PREFIX):
            request.user = AnonymousUser()
            request.api_session = None
            header = request.headers.get("Authorization", "")
            scheme, _, token = header.partition(" ")
            if scheme.lower() == "bearer" and token:
                from .tokens import authenticate_access_token

                result = authenticate_access_token(token.strip())
                if result is not None:
                    request.user, request.api_session = result
        return self.get_response(request)
