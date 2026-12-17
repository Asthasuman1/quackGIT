
import secrets
from datetime import datetime, timedelta, timezone


_sessions: dict[str, dict] = {}


def create_session(
    user: dict,
    token_data: dict,
    provider: str = "github",
) -> tuple[str, dict]:
    """
    Create an authenticated application session.

    Args:
        user: Authenticated GitHub or GitLab user information.
        token_data: OAuth token response.
        provider: OAuth provider ("github" or "gitlab").

    Returns:
        A tuple containing the session ID and session data.
    """
    if provider not in {"github", "gitlab"}:
        raise ValueError(
            f"Unsupported authentication provider: {provider}"
        )

    access_token = token_data.get("access_token")

    if not access_token:
        raise ValueError("OAuth access token is missing")

    session_id = secrets.token_urlsafe(32)

    expires_in = token_data.get("expires_in", 28800)

    _sessions[session_id] = {
        "user": user,
        "provider": provider,
        "access_token": access_token,
        "refresh_token": token_data.get("refresh_token"),
        "expires_at": (
            datetime.now(timezone.utc)
            + timedelta(seconds=expires_in)
        ),
    }

    return session_id, _sessions[session_id]


def get_session(session_id: str) -> dict | None:
    """Retrieve an existing application session."""
    session = _sessions.get(session_id)

    if not session:
        return None

    if datetime.now(timezone.utc) >= session["expires_at"]:
        delete_session(session_id)
        return None

    return session


def delete_session(session_id: str) -> None:
    """Delete an application session."""
    _sessions.pop(session_id, None)
