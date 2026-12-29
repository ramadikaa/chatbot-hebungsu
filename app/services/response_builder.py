import random
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.services.knowledge_service import KnowledgeService


def now_local(tz_name: str | None = None) -> datetime:
    return datetime.now(ZoneInfo(tz_name or settings.timezone))


def get_waktu_label(dt: datetime) -> str:
    hour = dt.hour
    if 4 <= hour < 11:
        return "pagi"
    if 11 <= hour < 15:
        return "siang"
    if 15 <= hour < 18:
        return "sore"
    return "malam"


def is_outside_business_hours(
    company_info: dict[str, Any],
    dt: datetime | None = None,
) -> bool:
    current = dt or now_local(company_info.get("timezone"))
    summary = company_info.get("business_hours_summary", {})
    open_str = summary.get("earliest_open", "05:00")
    close_str = summary.get("latest_close", "16:00")
    hhmm = current.strftime("%H:%M")
    return hhmm < open_str or hhmm >= close_str


def is_after_order_cutoff(
    company_info: dict[str, Any],
    dt: datetime | None = None,
) -> bool:
    current = dt or now_local(company_info.get("timezone"))
    cutoff_hour = company_info.get("order_policy", {}).get(
        "same_day_cutoff_hour",
        settings.order_cutoff_hour,
    )
    return current.hour >= int(cutoff_hour)


class ResponseBuilder:
    """Memilih variasi kalimat alami (0 token AI) tanpa mengulang yang sama berturut-turut."""

    def __init__(self, knowledge_service: KnowledgeService | None = None):
        self.knowledge = knowledge_service or KnowledgeService()

    def pick_variation(
        self,
        key: str,
        context: dict[str, Any] | None = None,
        fallback: str = "",
        **fmt: Any,
    ) -> str:
        options = self.knowledge.get_variations(key)
        if not options:
            return fallback.format(**fmt) if fmt else fallback

        last_map = context.setdefault("_last_var", {}) if context is not None else {}
        last_idx = last_map.get(key)

        candidates = list(range(len(options)))
        if len(candidates) > 1 and last_idx in candidates:
            candidates.remove(last_idx)

        chosen_idx = random.choice(candidates)
        if context is not None:
            last_map[key] = chosen_idx

        template = options[chosen_idx]
        if fmt:
            try:
                return template.format(**fmt)
            except KeyError:
                return template
        return template

    def build_greeting(
        self,
        display_name: str | None = None,
        context: dict[str, Any] | None = None,
        dt: datetime | None = None,
    ) -> str:
        company = self.knowledge.get_company_info()
        current = dt or now_local(company.get("timezone"))
        waktu = get_waktu_label(current)
        sapaan_nama = f" Kak {display_name.strip()}" if display_name and display_name.strip() else ""
        return self.pick_variation(
            "greeting_openers",
            context=context,
            fallback="Halo, selamat {waktu}{sapaan_nama}! Selamat datang di *PD. Daging Sapi HE Bungsu*.",
            waktu=waktu,
            sapaan_nama=sapaan_nama,
        )
