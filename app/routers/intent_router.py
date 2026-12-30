import re
from typing import Any


class IntentRouter:
    """Mengidentifikasi maksud pesan pelanggan PD. Daging Sapi HE Bungsu."""

    MENU_MAPPING = {
        "1": "CATALOG",
        "2": "ORDER",
        "3": "B2B",
        "4": "LOCATION",
        "5": "PAYMENT",
        "6": "PROMO",
        "7": "AI_QA",
        "8": "ADMIN",
    }

    COMMANDS = {
        "menu": "MENU",
        "bantuan": "HELP",
        "help": "HELP",
        "kembali": "BACK",
        "back": "BACK",
        "mulai": "START",
        "start": "START",
        "batal": "CANCEL",
        "cancel": "CANCEL",
        "admin": "ADMIN",
        "katalog": "CATALOG",
        "harga": "CATALOG",
        "stok": "CATALOG",
        "pesan": "ORDER",
        "order": "ORDER",
        "beli": "ORDER",
        "grosir": "B2B",
        "usaha": "B2B",
        "lokasi": "LOCATION",
        "alamat": "LOCATION",
        "bayar": "PAYMENT",
        "promo": "PROMO",
        # Salam pembuka menampilkan sambutan + menu 1–8.
        "halo": "START",
        "hai": "START",
        "hi": "START",
        "hello": "START",
        "p": "START",
        "assalamualaikum": "START",
        "assalamu'alaikum": "START",
        "selamat pagi": "START",
        "selamat siang": "START",
        "selamat sore": "START",
        "selamat malam": "START",
        "terima kasih": "THANKS",
        "terimakasih": "THANKS",
        "makasih": "THANKS",
        "thanks": "THANKS",
    }

    INTENT_KEYWORDS = {
        "ADMIN": [
            "hubungi admin",
            "hubungkan saya dengan admin",
            "kontak admin",
            "customer service",
            "bicara dengan admin",
            "bicara dengan orang",
            "minta admin",
            "bantuan admin",
            "cs toko",
        ],
        "PROMO": [
            "promo",
            "diskon",
            "potongan harga",
            "paket hemat",
            "penawaran spesial",
        ],
        "B2B": [
            "grosir",
            "partai besar",
            "jumlah besar",
            "langganan usaha",
            "warung",
            "rumah makan",
            "katering",
            "catering",
            "hajatan",
            "qurban",
            "kurban",
            "rutin tiap",
        ],
        "LOCATION": [
            "lokasi",
            "alamat",
            "lapak",
            "gudang",
            "maps",
            "jam buka",
            "buka jam",
            "tutup jam",
            "buka tutup",
            "dimana",
            "di mana",
        ],
        "PAYMENT": [
            "cara pesan",
            "cara bayar",
            "pembayaran",
            "transfer",
            "rekening",
            "cod",
            "ongkir",
            "bisa antar",
            "delivery",
            "ojol",
            "kurir",
            "dp",
            "uang muka",
        ],
        "CATALOG": [
            "katalog",
            "daftar harga",
            "harga daging",
            "list harga",
            "menu daging",
            "harga hari ini",
            "stok hari ini",
            "ready apa",
            "ada apa saja",
            "jual apa",
        ],
        "ORDER": [
            "mau pesan",
            "mau order",
            "pesan daging",
            "order daging",
            "mau beli",
            "saya pesan",
            "catat pesanan",
            "pre order",
            "preorder",
        ],
        "PRODUCT_DETAIL": [
            "has dalam",
            "tenderloin",
            "has luar",
            "sirloin",
            "daging paha",
            "paha sapi",
            "sengkel",
            "sandung lamur",
            "brisket",
            "tetelan",
            "tulang sop",
            "tulang iga",
            "daging giling",
            "hati sapi",
        ],
        "FAQ": [
            "minimal beli",
            "min beli",
            "selisih timbangan",
            "cara simpan",
            "tahan lama",
            "freezer",
            "halal",
            "batal",
            "ubah jadwal",
            "buat rendang",
            "bikin rendang",
            "untuk rendang",
            "buat soto",
            "bikin soto",
            "buat rawon",
            "bikin rawon",
            "buat sop",
            "bikin sop",
            "buat semur",
            "bikin semur",
            "buat steak",
            "bikin steak",
            "buat bakso",
            "bikin bakso",
        ],
    }

    def normalize(self, message: str) -> str:
        message = message.lower().strip()
        message = re.sub(r"\s+", " ", message)
        return message

    def classify(self, message: str) -> dict[str, Any]:
        if not isinstance(message, str) or not message.strip():
            return self._result("UNKNOWN", "fallback", "")

        normalized = self.normalize(message)

        # 1. Perintah global & salam.
        if normalized in self.COMMANDS:
            return self._result(self.COMMANDS[normalized], "command", normalized)

        # 2. Menu angka 1–8.
        if normalized in self.MENU_MAPPING:
            return self._result(self.MENU_MAPPING[normalized], "menu", normalized)

        # 2b. Pernyataan memilih bayar COD / tunai (bukan pertanyaan cara bayar).
        if "?" not in normalized and not any(
            q in normalized for q in ("bisa ", "apa ", "apakah ", "gimana", "bagaimana", "cara ")
        ):
            if re.search(
                r"\b(cod|bayar\s+(?:di\s*tempat|ditempat|tunai|cash|pas\s+(?:di)?ambil|saat\s+(?:di)?terima))\b",
                normalized,
            ):
                if normalized != "cod":
                    return self._result("PAYMENT_COD_CHOICE", "rule", normalized)

        # 3. Prioritas intent bisnis (cek sapaan + pertanyaan di belakang, mis. "assalamualaikum, pagi pak")
        priority = [
            "ADMIN",
            "PROMO",
            "B2B",
            "ORDER",
            "LOCATION",
            "PAYMENT",
            "CATALOG",
            "PRODUCT_DETAIL",
            "FAQ",
        ]

        for intent in priority:
            if any(keyword in normalized for keyword in self.INTENT_KEYWORDS[intent]):
                return self._result(intent, "rule", normalized)

        # Salam singkat yang disertai sapaan tambahan ("assalamualaikum pak", "halo kak")
        if re.match(r"^(assalamu'?alaikum|halo|hai|hi|selamat\s+(pagi|siang|sore|malam))\b", normalized):
            if len(normalized.split()) <= 4 and "?" not in normalized:
                return self._result("START", "command", normalized)

        # 4. Pertanyaan umum yang tidak cocok aturan -> AI fallback ringan.
        return self._result("UNKNOWN", "ai", normalized)

    @staticmethod
    def _result(intent: str, source: str, query: str) -> dict[str, Any]:
        return {"intent": intent, "source": source, "query": query}


intent_router = IntentRouter()
