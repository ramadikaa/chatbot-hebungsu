
import re
from typing import Any

from app.database import repository


class CustomerService:
    """
    Mengelola identitas pelanggan berdasarkan nomor WhatsApp.

    Tanggung jawab:
    - Normalisasi nomor WhatsApp.
    - Mencari pelanggan berdasarkan nomor.
    - Membuat pelanggan baru jika belum terdaftar.
    - Memperbarui nama pelanggan.
    """

    @staticmethod
    def normalize_phone_number(phone_number: str) -> str:
        """
        Menormalisasi nomor WhatsApp menjadi format internasional
        tanpa tanda +, spasi, atau karakter lainnya.

        Contoh:
        081234567890   -> 6281234567890
        +6281234567890 -> 6281234567890
        6281234567890  -> 6281234567890
        """

        if not isinstance(phone_number, str):
            raise ValueError("Nomor WhatsApp harus berupa string.")

        normalized = re.sub(r"\D", "", phone_number)

        if not normalized:
            raise ValueError("Nomor WhatsApp tidak boleh kosong.")

        # Normalisasi nomor Indonesia.
        if normalized.startswith("0"):
            normalized = "62" + normalized[1:]
        elif normalized.startswith("8"):
            normalized = "62" + normalized

        # Validasi format dasar nomor internasional.
        if not normalized.isdigit() or not 8 <= len(normalized) <= 15:
            raise ValueError("Format nomor WhatsApp tidak valid.")

        return normalized

    def get_or_create_customer(
        self,
        phone_number: str,
        display_name: str | None = None,
    ) -> dict[str, Any]:
        """
        Mengambil pelanggan berdasarkan nomor WhatsApp.

        Jika belum tersedia, pelanggan baru akan dibuat.
        Jika sudah tersedia dan nama baru diberikan,
        nama pelanggan akan diperbarui.
        """

        normalized_phone = self.normalize_phone_number(
            phone_number
        )

        customer = repository.get_customer_by_phone(
            normalized_phone
        )

        if customer:
            if (
                display_name
                and display_name.strip()
                and display_name.strip() != customer.get("display_name")
            ):
                customer = repository.update_customer(
                    customer["id"],
                    display_name.strip(),
                )

            return customer

        try:
            return repository.create_customer(
                phone_number=normalized_phone,
                display_name=(
                    display_name.strip()
                    if display_name and display_name.strip()
                    else None
                ),
            )
        except Exception:
            # Menangani kemungkinan dua webhook bersamaan
            # membuat pelanggan dengan nomor yang sama.
            existing_customer = repository.get_customer_by_phone(
                normalized_phone
            )

            if existing_customer:
                return existing_customer

            raise

    def get_customer(self, phone_number: str) -> dict[str, Any] | None:
        """Mengambil pelanggan berdasarkan nomor WhatsApp."""

        normalized_phone = self.normalize_phone_number(
            phone_number
        )

        return repository.get_customer_by_phone(
            normalized_phone
        )

    def update_customer_name(
        self,
        customer_id: int,
        display_name: str,
    ) -> dict[str, Any] | None:
        """Memperbarui nama pelanggan."""

        if not isinstance(display_name, str) or not display_name.strip():
            raise ValueError("Nama pelanggan tidak boleh kosong.")

        return repository.update_customer(
            customer_id=customer_id,
            display_name=display_name.strip(),
        )
