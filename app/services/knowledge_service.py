import json
import re
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parents[2]
KNOWLEDGE_DIR = BASE_DIR / "knowledge"


class KnowledgeService:
    """Membaca dan mencari informasi statis PD. Daging Sapi HE Bungsu dari JSON."""

    FILES = {
        "company": "company.json",
        "bot_config": "bot_config.json",
        "faq": "faq.json",
    }

    def __init__(self, knowledge_dir: Path | None = None):
        self.knowledge_dir = knowledge_dir or KNOWLEDGE_DIR

    def _load_json(self, key: str) -> Any:
        filename = self.FILES.get(key)

        if not filename:
            raise ValueError(f"Knowledge file tidak dikenal: {key}")

        file_path = self.knowledge_dir / filename

        if not file_path.exists():
            raise FileNotFoundError(
                f"File Knowledge Base tidak ditemukan: {file_path}"
            )

        try:
            with file_path.open("r", encoding="utf-8") as file:
                return json.load(file)
        except json.JSONDecodeError as error:
            raise ValueError(
                f"Format JSON tidak valid pada {filename}: {error}"
            ) from error

    @staticmethod
    def _normalize(value: str) -> str:
        value = value.lower().strip()
        value = re.sub(r"\s+", " ", value)
        return value

    def get_company_info(self) -> dict[str, Any]:
        return self._load_json("company")

    def get_bot_config(self) -> dict[str, Any]:
        return self._load_json("bot_config")

    def get_main_menu(self) -> list[dict[str, Any]]:
        config = self.get_bot_config()
        return [
            item
            for item in config.get("main_menu", [])
            if isinstance(item, dict) and item.get("enabled", True)
        ]

    def get_variations(self, key: str) -> list[str]:
        config = self.get_bot_config()
        variations = config.get("variations", {})
        items = variations.get(key, [])
        return [item for item in items if isinstance(item, str) and item.strip()]

    def get_faqs(self) -> list[dict[str, Any]]:
        return self._load_json("faq")

    def search_faq(self, question: str) -> list[dict[str, Any]]:
        normalized_input = self._normalize(question)

        if not normalized_input:
            return []

        faqs = self.get_faqs()
        results = []

        for faq in faqs:
            keywords = [
                self._normalize(keyword)
                for keyword in faq.get("keywords", [])
            ]
            normalized_question = self._normalize(faq.get("question", ""))

            score = 0
            if normalized_question and normalized_question in normalized_input:
                score += 3

            for keyword in keywords:
                if keyword and keyword in normalized_input:
                    score += 2

            if score > 0:
                results.append({**faq, "match_score": score})

        return sorted(
            results,
            key=lambda item: item["match_score"],
            reverse=True,
        )
