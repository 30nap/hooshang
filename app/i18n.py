"""Bilingual (Persian / English) localization helpers and template lookup."""

from __future__ import annotations

from typing import Any

from app.locales.en import EN_STRINGS
from app.locales.fa import FA_STRINGS

SUPPORTED_LANGUAGES = ("fa", "en")

STRINGS: dict[str, dict[str, str]] = {
    "fa": FA_STRINGS,
    "en": EN_STRINGS,
}


def normalize_lang(lang: str | None) -> str:
    """Return 'fa' or 'en', defaulting to 'fa'."""
    return lang if lang in SUPPORTED_LANGUAGES else "fa"


def t(lang: str | None, key: str, **kwargs: Any) -> str:
    """Look up a localized template string and format placeholders cleanly."""
    clean_lang = normalize_lang(lang)
    template = STRINGS[clean_lang].get(key) or STRINGS["fa"].get(key, key)
    return template.format(**kwargs) if kwargs else template


def pick_lang(entry: dict[str, Any], lang: str | None, prefix: str = "") -> Any:
    """Select localized field from a dict with `_fa` / `_en` keys or nested `{fa, en}` dict."""
    clean_lang = normalize_lang(lang)
    if prefix:
        key = f"{prefix}_{clean_lang}"
        if key in entry:
            return entry[key]
        return entry.get(f"{prefix}_fa")
    if clean_lang in entry:
        return entry[clean_lang]
    return entry.get("fa")
