"""Google OAuth 2.0 (Gmail read-only and Calendar) through the pinned outbound client.

Off until GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET are set. Register the redirect
URI shown on the Connections page (…/assistant/connections/google/callback/) in Google Cloud.
"""

import json
from datetime import timedelta
from urllib.parse import quote, urlencode

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

from security.outbound import request_json_with_status

from .base import ProviderAuthError, ProviderError, TokenSet

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # nosec B105 - endpoint, not a secret
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
GMAIL_MESSAGES_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
CALENDAR_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
ALLOWED_HOSTS = {"oauth2.googleapis.com", "openidconnect.googleapis.com", "gmail.googleapis.com", "www.googleapis.com"}
MAX_BYTES = 500_000

SCOPES = {
    "email.read": "https://www.googleapis.com/auth/gmail.readonly",
    "calendar.read": "https://www.googleapis.com/auth/calendar.readonly",
    "calendar.write": "https://www.googleapis.com/auth/calendar.events",
}
IDENTITY_SCOPES = ("openid", "email")


def _form(data):
    return urlencode(data).encode()


class GoogleAdapter:
    def __init__(self, spec):
        self.spec = spec
        self.client_id = settings.GOOGLE_OAUTH_CLIENT_ID
        self.client_secret = settings.GOOGLE_OAUTH_CLIENT_SECRET

    def _call(self, method, url, *, token=None, form=None, json_body=None, params=None):
        headers = {}
        body = None
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if form is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body = _form(form)
        elif json_body is not None:
            body = json.dumps(json_body).encode()
        try:
            status, payload = request_json_with_status(
                method, url, body=body, headers=headers, allowed_hosts=ALLOWED_HOSTS,
                timeout=settings.CONNECTORS_TIMEOUT_SECONDS, max_bytes=MAX_BYTES, params=params,
            )
        except (OSError, ValueError, ValidationError) as exc:
            raise ProviderError("Google could not be reached. Try again shortly.") from exc
        if status in (400, 401) and (token or (form or {}).get("grant_type") == "refresh_token"):
            raise ProviderAuthError("Google rejected the saved sign-in. Reconnect Google to continue.")
        if status != 200 or not isinstance(payload, dict):
            raise ProviderError(f"Google answered with HTTP {status}.")
        return payload

    # OAuth

    def authorization_url(self, *, state, code_challenge, redirect_uri):
        query = urlencode({
            "client_id": self.client_id, "redirect_uri": redirect_uri, "response_type": "code",
            "scope": " ".join((*IDENTITY_SCOPES, *(SCOPES[code] for code in self.spec.capabilities))),
            "state": state, "code_challenge": code_challenge, "code_challenge_method": "S256",
            "access_type": "offline", "prompt": "consent", "include_granted_scopes": "true",
        })
        return f"{AUTHORIZE_URL}?{query}"

    def _token_set(self, payload, *, refresh_token=""):
        access = payload.get("access_token")
        if not isinstance(access, str) or not access:
            raise ProviderError("Google returned no access token.")
        granted = set(str(payload.get("scope", "")).split())
        capabilities = tuple(code for code, scope in SCOPES.items() if scope in granted)
        expires_in = payload.get("expires_in")
        return TokenSet(
            access_token=access, refresh_token=payload.get("refresh_token") or refresh_token,
            expires_in=expires_in if isinstance(expires_in, int) else None, scopes=capabilities,
        )

    def exchange_code(self, *, code, code_verifier, redirect_uri):
        payload = self._call("POST", TOKEN_URL, form={
            "code": code, "client_id": self.client_id, "client_secret": self.client_secret,
            "redirect_uri": redirect_uri, "grant_type": "authorization_code", "code_verifier": code_verifier,
        })
        tokens = self._token_set(payload)
        label = ""
        try:
            info = self._call("GET", USERINFO_URL, token=tokens.access_token)
            label = str(info.get("email", ""))[:120]
        except ProviderError:
            pass
        return TokenSet(tokens.access_token, tokens.refresh_token, tokens.expires_in, tokens.scopes, label)

    def refresh(self, refresh_token):
        payload = self._call("POST", TOKEN_URL, form={
            "client_id": self.client_id, "client_secret": self.client_secret,
            "refresh_token": refresh_token, "grant_type": "refresh_token",
        })
        return self._token_set(payload, refresh_token=refresh_token)

    def revoke(self, token):
        self._call("POST", REVOKE_URL, form={"token": token})

    # Gmail (read-only)

    def search_messages(self, access_token, *, query, limit=5):
        listing = self._call("GET", GMAIL_MESSAGES_URL, token=access_token, params={"q": query[:200], "maxResults": limit})
        results = []
        for item in (listing.get("messages") or [])[:limit]:
            message_id = str(item.get("id", ""))
            if not message_id.isalnum():
                continue
            message = self._call(
                "GET", f"{GMAIL_MESSAGES_URL}/{quote(message_id, safe='')}", token=access_token,
                params={"format": "metadata", "metadataHeaders": ["Subject", "From", "Date"]},
            )
            headers = {h.get("name"): str(h.get("value", ""))[:200] for h in (message.get("payload") or {}).get("headers", [])}
            results.append({
                "subject": headers.get("Subject", "(no subject)"), "from": headers.get("From", ""),
                "date": headers.get("Date", ""), "snippet": str(message.get("snippet", ""))[:300],
            })
        return results

    # Calendar

    def upcoming_events(self, access_token, *, limit=10):
        payload = self._call("GET", CALENDAR_EVENTS_URL, token=access_token, params={
            "timeMin": timezone.now().isoformat(), "maxResults": limit, "singleEvents": "true", "orderBy": "startTime",
        })
        return [
            {
                "summary": str(item.get("summary", "(untitled)"))[:200],
                "start": str((item.get("start") or {}).get("dateTime") or (item.get("start") or {}).get("date") or ""),
            }
            for item in (payload.get("items") or [])[:limit]
        ]

    def create_event(self, access_token, *, summary, start, duration_minutes=30, description=""):
        end = start + timedelta(minutes=duration_minutes)
        payload = self._call("POST", CALENDAR_EVENTS_URL, token=access_token, json_body={
            "summary": summary[:200], "description": description[:1000],
            "start": {"dateTime": start.isoformat()}, "end": {"dateTime": end.isoformat()},
        })
        return {"event_id": str(payload.get("id", ""))[:120], "summary": summary[:200], "start": start.isoformat()}
