from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from itsdangerous import BadSignature, SignatureExpired, TimestampSigner

if TYPE_CHECKING:
    from starlette.requests import Request

    from app.shared_kernel.infra.redis import SessionStore


@dataclass(frozen=True)
class SessionData:
    user_id: str
    email: str
    roles: list[str]
    locale: str
    ip: str
    ua: str
    created_at: str
    last_seen_at: str


class SessionManager:
    """Manages server-side sessions backed by Redis with HMAC-signed cookies."""

    def __init__(
        self,
        store: SessionStore,
        secret_key: str,
        ttl: int = 86400,
        cookie_name: str = "session_id",
    ) -> None:
        self._store = store
        self._signer = TimestampSigner(secret_key)
        self._ttl = ttl
        self._cookie_name = cookie_name

    async def create_session(
        self, user_id: str, email: str, roles: list[str], request: Request, locale: str = "en"
    ) -> str:
        """Create a session in Redis and return the signed cookie value."""
        session_id = str(uuid.uuid4())
        now = datetime.now(tz=UTC).isoformat()
        data = {
            "user_id": user_id,
            "email": email,
            "roles": roles,
            "locale": locale,
            "ip": request.client.host if request.client else "",
            "ua": request.headers.get("user-agent", ""),
            "created_at": now,
            "last_seen_at": now,
        }
        await self._store.set(session_id, data, self._ttl)
        return self._signer.sign(session_id).decode()

    async def load_session(self, signed_cookie: str) -> SessionData | None:
        """Verify the signed cookie and load session data from Redis."""
        try:
            session_id = self._signer.unsign(signed_cookie, max_age=self._ttl).decode()
        except (BadSignature, SignatureExpired):
            return None
        data = await self._store.get(session_id)
        if data is None:
            return None
        return SessionData(**data)

    async def destroy_session(self, signed_cookie: str) -> None:
        try:
            session_id = self._signer.unsign(signed_cookie, max_age=self._ttl).decode()
        except (BadSignature, SignatureExpired):
            return
        await self._store.delete(session_id)

    async def refresh_session(self, signed_cookie: str) -> None:
        try:
            session_id = self._signer.unsign(signed_cookie, max_age=self._ttl).decode()
        except (BadSignature, SignatureExpired):
            return
        await self._store.refresh_ttl(session_id, self._ttl)

    @property
    def cookie_name(self) -> str:
        return self._cookie_name
