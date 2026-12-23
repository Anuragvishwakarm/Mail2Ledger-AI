from .base import EmailProvider
from .gmail.oauth import GmailProvider

_PROVIDERS: dict[str, type[EmailProvider]] = {"gmail": GmailProvider}


def get_provider(name: str) -> EmailProvider:
    try:
        return _PROVIDERS[name]()
    except KeyError as exc:
        raise ValueError(f"Unknown email provider: {name}") from exc
