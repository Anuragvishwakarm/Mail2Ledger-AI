"""
Google OAuth 2.0 for Gmail (web server flow, run entirely on the backend).

- Authorization URL with PKCE (S256), state, offline access and forced consent
  (so Google always returns a refresh token).
- Code exchange and token refresh against Google's token endpoint.
- Account identity from the signed ID token, verified with google-auth.
- Revocation through Google's revoke endpoint.

Nothing in this module logs or returns token values in error messages.
"""

import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import requests
from django.conf import settings
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from ..base import AccountIdentity, EmailProvider, ProviderAuthError, ProviderError, ProviderTemporaryError, TokenBundle
from . import scopes as gmail_scopes

logger = logging.getLogger(__name__)

AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"  # noqa: S105 (URL, not a secret)
REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"
GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
TIMEOUT = 10


def _bundle_from_response(data: dict) -> TokenBundle:
    expires_in = data.get("expires_in")
    return TokenBundle(
        access_token=data["access_token"],
        refresh_token=data.get("refresh_token"),
        expires_at=datetime.now(UTC) + timedelta(seconds=int(expires_in)) if expires_in else None,
        scopes=gmail_scopes.normalize(data.get("scope", "")),
        id_token=data.get("id_token"),
    )


class GmailProvider(EmailProvider):
    name = "gmail"

    def __init__(self):
        self.client_id = settings.GOOGLE_CLIENT_ID
        self.client_secret = settings.GOOGLE_CLIENT_SECRET
        self.redirect_uri = settings.GOOGLE_REDIRECT_URI

    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret and self.redirect_uri)

    def required_scopes(self) -> list[str]:
        chosen = gmail_scopes.READ_SCOPES if settings.GMAIL_READ_ENABLED else gmail_scopes.IDENTITY_SCOPES
        return gmail_scopes.normalize(chosen)

    def build_authorization_url(self, state: str, code_challenge: str, login_hint: str | None = None) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": " ".join(self.required_scopes()),
            "access_type": "offline",
            "prompt": "consent select_account",
            "include_granted_scopes": "true",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        if login_hint:
            params["login_hint"] = login_hint
        return f"{AUTH_ENDPOINT}?{urlencode(params)}"

    def _token_request(self, payload: dict) -> dict:
        payload = {**payload, "client_id": self.client_id, "client_secret": self.client_secret}
        try:
            res = requests.post(TOKEN_ENDPOINT, data=payload, timeout=TIMEOUT)
        except requests.RequestException as exc:
            raise ProviderTemporaryError("Could not reach Google.") from exc
        if res.status_code >= 500:
            raise ProviderTemporaryError(f"Google returned HTTP {res.status_code}.")
        try:
            data = res.json()
        except ValueError as exc:
            raise ProviderError("Google returned an unreadable response.") from exc
        if res.status_code != 200:
            error = data.get("error", "unknown_error")
            if error == "invalid_grant":
                raise ProviderAuthError("Google rejected the grant (invalid_grant).")
            raise ProviderError(f"Google token request failed ({error}).")
        if "access_token" not in data:
            raise ProviderError("Google response had no access token.")
        return data

    def exchange_code(self, code: str, code_verifier: str) -> TokenBundle:
        data = self._token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": code_verifier,
                "redirect_uri": self.redirect_uri,
            }
        )
        return _bundle_from_response(data)

    def identify(self, tokens: TokenBundle) -> AccountIdentity:
        if not tokens.id_token:
            raise ProviderError("Google did not return an ID token.")
        try:
            claims = google_id_token.verify_oauth2_token(
                tokens.id_token, google_requests.Request(), audience=self.client_id
            )
        except ValueError as exc:
            raise ProviderError("Google ID token could not be verified.") from exc
        if claims.get("iss") not in GOOGLE_ISSUERS:
            raise ProviderError("Google ID token has an unexpected issuer.")
        if not claims.get("sub") or not claims.get("email"):
            raise ProviderError("Google ID token is missing the account id or email.")
        return AccountIdentity(
            account_id=str(claims["sub"]),
            email=str(claims["email"]).lower(),
            email_verified=bool(claims.get("email_verified")),
        )

    def refresh(self, refresh_token: str) -> TokenBundle:
        data = self._token_request({"grant_type": "refresh_token", "refresh_token": refresh_token})
        return _bundle_from_response(data)

    def revoke(self, token: str) -> bool:
        try:
            res = requests.post(REVOKE_ENDPOINT, data={"token": token}, timeout=TIMEOUT)
        except requests.RequestException:
            logger.warning("Google revoke request failed: network error")
            return False
        # 400 invalid_token means it was already revoked or expired: nothing left to revoke.
        if res.status_code in (200, 400):
            return True
        logger.warning("Google revoke request failed: HTTP %s", res.status_code)
        return False
