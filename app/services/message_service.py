
from typing import Any

from app.database import repository


class MessageService:
    """
    Mengelola penyimpanan pesan dan riwayat percakapan.

    Mendukung pesan customer, admin, bot, dan system.
    """

    def save_message(
        self,
        customer_id: int | None = None,
        session_id: int | None = None,
        ticket_id: int | None = None,
        provider_message_id: str | None = None,
        provider_inbox_id: str | None = None,
        direction: str = "inbound",
        sender_type: str = "customer",
        sender_phone: str | None = None,
        recipient_phone: str | None = None,
        message_type: str = "text",
        content: str | None = None,
        status: str = "received",
        provider_timestamp: str | None = None,
    ) -> dict[str, Any]:

        if content is None or not content.strip():
            raise ValueError("Isi pesan tidak boleh kosong.")

        return repository.create_message(
            customer_id=customer_id,
            session_id=session_id,
            ticket_id=ticket_id,
            provider_message_id=provider_message_id,
            provider_inbox_id=provider_inbox_id,
            direction=direction,
            sender_type=sender_type,
            sender_phone=sender_phone,
            recipient_phone=recipient_phone,
            message_type=message_type,
            content=content.strip(),
            status=status,
            provider_timestamp=provider_timestamp,
        )

    def get_message(self, message_id: int) -> dict[str, Any] | None:
        return repository.get_message_by_id(message_id)

    def get_customer_messages(
        self,
        customer_id: int,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("Limit minimal 1.")

        messages = repository.get_messages_by_customer(
            customer_id=customer_id,
            limit=limit,
        )

        # Repository mengembalikan urutan terbaru terlebih dahulu.
        return list(reversed(messages))

    def get_session_messages(
        self,
        session_id: int,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """
        Mengambil riwayat pesan dari sesi tertentu
        dalam urutan kronologis.
        """

        if limit < 1:
            raise ValueError("Limit harus lebih besar dari 0.")

        session = repository.get_session_by_id(session_id)

        if not session:
            raise ValueError("Sesi tidak ditemukan.")

        messages = repository.get_messages_by_session(
            session_id=session_id,
            limit=limit,
        )

        return list(reversed(messages))


    def get_conversation_history(
        self,
        customer_id: int,
        limit: int = 10,
        session_id: int | None = None,
    ) -> list[dict[str, str]]:
        """
        Menyiapkan riwayat percakapan untuk AI.

        Hanya pesan teks yang relevan dan telah diterima,
        diproses, atau berhasil dikirim yang disertakan.
        """

        if limit < 1:
            raise ValueError("Limit harus lebih besar dari 0.")

        if session_id is not None:
            session = repository.get_session_by_id(session_id)

            if not session:
                raise ValueError("Sesi tidak ditemukan.")

            if session["customer_id"] != customer_id:
                raise ValueError(
                    "Sesi bukan milik pelanggan tersebut."
                )

            messages = repository.get_messages_by_session(
                session_id=session_id,
                limit=limit * 3,
            )
        else:
            messages = repository.get_messages_by_customer(
                customer_id=customer_id,
                limit=limit * 3,
            )

        history = []

        for message in reversed(messages):
            if message.get("message_type") != "text":
                continue

            if message.get("direction") == "internal":
                continue

            if message.get("status") not in (
                "received",
                "processed",
                "sent",
            ):
                continue

            sender_type = message.get("sender_type")

            if sender_type == "customer":
                role = "user"
            elif sender_type in ("bot", "admin"):
                role = "assistant"
            else:
                continue

            content = message.get("content")

            if not isinstance(content, str) or not content.strip():
                continue

            history.append({
                "role": role,
                "content": content.strip(),
            })

        return history[-limit:]
        
    def update_message_status(
        self,
        message_id: int,
        status: str,
        error_detail: str | None = None,
    ) -> dict[str, Any] | None:

        return repository.update_message_status(
            message_id=message_id,
            status=status,
            error_detail=error_detail,
        )

    def _get_session_customer_id(self, session_id: int) -> int:
        session = repository.get_session_by_id(session_id)

        if not session:
            raise ValueError("Session tidak ditemukan.")

        return session["customer_id"]
