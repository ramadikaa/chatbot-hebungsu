
from typing import Any

from app.database import repository


class SessionService:
    """
    Mengelola siklus hidup session percakapan pelanggan.

    Timeout default: 30 menit.
    Session yang expired tidak menutup tiket admin.
    """

    def __init__(self, timeout_minutes: int = 30):
        if timeout_minutes < 1:
            raise ValueError("Timeout session minimal 1 menit.")

        self.timeout_minutes = timeout_minutes

    def get_or_create_session(
        self,
        customer_id: int,
        current_intent: str | None = None,
        flow_state: str | None = None,
        context: dict | None = None,
    ) -> dict[str, Any]:
        """
        Mengambil session aktif atau membuat session baru.

        Session yang sudah melewati expires_at akan di-expire
        terlebih dahulu.
        """

        session = repository.get_active_session(customer_id)

        if session:
            if self._is_expired(session):
                repository.expire_session(session["id"])
                session = None

        if session is None:
            return repository.create_session(
                customer_id=customer_id,
                timeout_minutes=self.timeout_minutes,
                current_intent=current_intent,
                flow_state=flow_state,
                context=context,
            )

        return session

    def get_session(
        self,
        session_id: int,
    ) -> dict[str, Any] | None:
        """Mengambil session berdasarkan ID."""

        return repository.get_session_by_id(session_id)

    def get_active_session(
        self,
        customer_id: int,
    ) -> dict[str, Any] | None:
        """Mengambil session aktif yang belum kedaluwarsa."""

        session = repository.get_active_session(customer_id)

        if session and self._is_expired(session):
            repository.expire_session(session["id"])
            return None

        return session

    def update_activity(
        self,
        session_id: int,
    ) -> dict[str, Any] | None:
        """Memperbarui aktivitas session."""

        session = repository.get_session_by_id(session_id)

        if not session or session["status"] != "active":
            return None

        if self._is_expired(session):
            repository.expire_session(session_id)
            return None

        return repository.update_session_activity(
            session_id=session_id,
            timeout_minutes=self.timeout_minutes,
        )

    def expire_session(self, session_id: int) -> bool:
        """Mengakhiri session secara manual."""

        return repository.expire_session(session_id)

    def _is_expired(self, session: dict) -> bool:
        """Memeriksa apakah waktu kedaluwarsa sudah tercapai."""

        from datetime import datetime, timezone

        expires_at = datetime.fromisoformat(
            session["expires_at"]
        )

        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        return datetime.now(timezone.utc) >= expires_at
