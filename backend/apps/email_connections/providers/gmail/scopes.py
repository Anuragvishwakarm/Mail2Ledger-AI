"""Google OAuth scopes. Minimum necessary only: never modify, send or delete."""

OPENID = "openid"
USERINFO_EMAIL = "https://www.googleapis.com/auth/userinfo.email"
USERINFO_PROFILE = "https://www.googleapis.com/auth/userinfo.profile"
GMAIL_READONLY = "https://www.googleapis.com/auth/gmail.readonly"

# Milestones 3-5: identify the account only.
IDENTITY_SCOPES = [OPENID, USERINFO_EMAIL, USERINFO_PROFILE]
# Milestone 6 onward: also read messages (read-only).
READ_SCOPES = [*IDENTITY_SCOPES, GMAIL_READONLY]

# Google sometimes reports short aliases for the identity scopes.
_ALIASES = {"email": USERINFO_EMAIL, "profile": USERINFO_PROFILE}


def normalize(scopes) -> list[str]:
    if isinstance(scopes, str):
        scopes = scopes.split()
    return sorted({_ALIASES.get(s, s) for s in scopes or []})
