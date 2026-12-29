import random
import time
from collections import deque

from app.core.config import settings


class OutboundGuard:
    """Proteksi anti-ban ringan: rate-limit per nomor, jeda typing alami, & spacing keluar."""

    def __init__(
        self,
        max_per_minute: int | None = None,
        min_interval_seconds: float | None = None,
        typing_enabled: bool | None = None,
        typing_min_seconds: float | None = None,
        typing_max_seconds: float | None = None,
    ):
        self.max_per_minute = (
            max_per_minute if max_per_minute is not None else settings.rate_limit_max_per_minute
        )
        self.min_interval_seconds = (
            min_interval_seconds
            if min_interval_seconds is not None
            else settings.outbound_min_interval_seconds
        )
        self.typing_enabled = (
            typing_enabled if typing_enabled is not None else settings.typing_delay_enabled
        )
        self.typing_min_seconds = (
            typing_min_seconds
            if typing_min_seconds is not None
            else settings.typing_delay_min_seconds
        )
        self.typing_max_seconds = (
            typing_max_seconds
            if typing_max_seconds is not None
            else settings.typing_delay_max_seconds
        )
        self._sent_windows: dict[str, deque[float]] = {}
        self._last_global_send: float = 0.0

    def _prune(self, recipient: str, now: float) -> deque[float]:
        window = self._sent_windows.setdefault(recipient, deque())
        cutoff = now - 60.0
        while window and window[0] <= cutoff:
            window.popleft()
        return window

    def check_and_record(self, recipient: str, now: float | None = None) -> bool:
        """Mengembalikan True jika pengiriman diizinkan, False jika melewati batas per menit."""
        ts = time.monotonic() if now is None else now
        window = self._prune(recipient, ts)
        if len(window) >= self.max_per_minute:
            return False
        window.append(ts)
        # Bersihkan bucket kosong agar memori tetap kecil.
        stale_keys = [k for k, q in self._sent_windows.items() if not q and k != recipient]
        for key in stale_keys:
            self._sent_windows.pop(key, None)
        return True

    def compute_typing_delay(self, message: str) -> float:
        """Menghitung jeda simulasi mengetik alami berdasarkan panjang teks."""
        if not self.typing_enabled:
            return 0.0
        low = max(0.0, self.typing_min_seconds)
        high = max(low, self.typing_max_seconds)
        length_bonus = min(high - low, len(message or "") / 250.0)
        base = low + length_bonus * 0.5
        jitter_low = max(low, base - 0.25)
        jitter_high = min(high, base + 0.35)
        return round(random.uniform(jitter_low, max(jitter_low, jitter_high)), 2)

    def reserve_global_wait(self, now: float | None = None) -> float:
        """Mengembalikan detik tunggu yang diperlukan untuk menjaga jarak antar pesan keluar."""
        if self.min_interval_seconds <= 0:
            return 0.0
        ts = time.monotonic() if now is None else now
        elapsed = ts - self._last_global_send
        wait = max(0.0, self.min_interval_seconds - elapsed)
        self._last_global_send = ts + wait
        return round(wait, 3)
