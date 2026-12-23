"""
Provider interface. Services talk to this, never to Google directly, so a
Microsoft/Outlook provider can be added later without touching the services.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


class ProviderError(Exception):
    """Unexpected provider failure. Safe message only; never includes tokens."""


class ProviderTemporaryError(ProviderError):
    """Network problem or provider 5xx: retrying later may work."""


class ProviderAuthError(ProviderError):
    """The grant is no longer valid (e.g. invalid_grant): the user must reconnect."""


@dataclass
class TokenBundle:
    access_token: str
    refresh_token: str | None
    expires_at: datetime | None
    scopes: list[str] = field(default_factory=list)
    id_token: str | None = None


@dataclass
class AccountIdentity:
    account_id: str
    email: str
    email_verified: bool


class EmailProvider(ABC):
    name: str

    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    def required_scopes(self) -> list[str]: ...

    @abstractmethod
    def build_authorization_url(self, state: str, code_challenge: str, login_hint: str | None = None) -> str: ...

    @abstractmethod
    def exchange_code(self, code: str, code_verifier: str) -> TokenBundle: ...

    @abstractmethod
    def identify(self, tokens: TokenBundle) -> AccountIdentity: ...

    @abstractmethod
    def refresh(self, refresh_token: str) -> TokenBundle: ...

    @abstractmethod
    def revoke(self, token: str) -> bool: ...
