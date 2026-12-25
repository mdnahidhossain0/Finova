import re
import uuid

# WalletConnect (Reown) relay and session-verification endpoints. Only the
# Web3 wallet page may reach them; every other page stays same-origin only.
WALLETCONNECT_CONNECT_SOURCES = (
    "wss://relay.walletconnect.org wss://relay.walletconnect.com "
    "https://verify.walletconnect.org https://verify.walletconnect.com"
)
WALLETCONNECT_FRAME_SOURCES = "https://verify.walletconnect.org https://verify.walletconnect.com"


# Chat pages where the message box offers voice input (browser speech recognition).
VOICE_CHAT_PATH = re.compile(r"^/assistant/(new|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/$")


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        spline_page = request.path == "/"
        # Identity verification records the face video and previews photos from blob: URLs.
        kyc_page = request.path == "/accounts/kyc/"
        if spline_page:
            image_sources = "img-src 'self' data: blob: https://app.spline.design;"
        elif kyc_page:
            image_sources = "img-src 'self' data: blob:;"
        else:
            image_sources = "img-src 'self' data:;"
        if spline_page:
            media_sources = "media-src data: blob:;"
        elif kyc_page:
            media_sources = "media-src 'self' blob:;"
        else:
            media_sources = ""
        script_sources = (
            "script-src 'self' https://unpkg.com 'unsafe-eval';"
            if spline_page else "script-src 'self';"
        )
        web3_page = request.path == "/web3/"
        if spline_page:
            connect_sources = "connect-src 'self' https://prod.spline.design https://unpkg.com https://cdn.spline.design;"
        elif web3_page:
            connect_sources = f"connect-src 'self' {WALLETCONNECT_CONNECT_SOURCES};"
        else:
            connect_sources = "connect-src 'self';"
        worker_sources = "worker-src 'self' blob:;" if spline_page else ""
        frame_sources = f"frame-src {WALLETCONNECT_FRAME_SOURCES};" if web3_page else ""
        response.headers.setdefault(
            "Content-Security-Policy",
            f"default-src 'self'; {image_sources} {media_sources} style-src 'self' 'unsafe-inline'; "
            f"{script_sources} {connect_sources} {worker_sources} {frame_sources} "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        )
        if web3_page:
            # QR scanning needs the camera; biometric unlock needs WebAuthn.
            permissions = (
                "camera=(self), microphone=(), geolocation=(), payment=(), "
                "publickey-credentials-get=(self), publickey-credentials-create=(self)"
            )
        elif kyc_page:
            # Camera only: the face video is recorded without sound.
            permissions = "camera=(self), microphone=(), geolocation=(), payment=()"
        elif VOICE_CHAT_PATH.match(request.path):
            permissions = "camera=(), microphone=(self), geolocation=(), payment=()"
        else:
            permissions = "camera=(), microphone=(), geolocation=(), payment=()"
        response.headers.setdefault("Permissions-Policy", permissions)
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.headers.setdefault("X-Request-ID", uuid.uuid4().hex)
        if getattr(request, "user", None) and request.user.is_authenticated:
            response.headers["Cache-Control"] = "private, no-store"
        if request.path.startswith("/accounts/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response
