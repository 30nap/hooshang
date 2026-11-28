"""Optional synchronous Gemini REST integration with offline fallbacks."""

from __future__ import annotations

import logging
import random

import requests

from app.i18n import normalize_lang

logger = logging.getLogger(__name__)

_OFFLINE_ROASTS_FA = (
    "{name} از بس آنلاینِ، دیگه وای‌فای خونه ازش اجازه می‌گیره! 📶",
    "{name} همونیه که تو بازی جاسوس همه‌چی رو لو می‌ده و بعد می‌گه «من فقط حدس زدم»! 🕵️",
    "می‌گن سرعت تصمیم‌گیری {name} تو دوراهی از لود شدن سایت ثبت‌نام خودرو هم کندتره 😅",
    "{name} اگه سکه‌هاش تو دنیای واقعی بود، الان نصف گروه رو شام مهمون می‌کرد... شایدم نه! 🪙",
)
_OFFLINE_ROASTS_EN = (
    "{name} is online so often that the Wi-Fi router asks them for permission first! 📶",
    "{name} is definitely the player who acts suspicious even when they aren't the Spy! 🕵️",
    "{name}'s decision speed in trivia is powered by dial-up internet 😅",
    "If {name}'s Hooshang coins were real money, they'd STILL forget their wallet! 🪙",
)

_OFFLINE_STORIES_FA = (
    "نصفه‌شب بود و تمام چراغ‌های گروه خاموش شده بود که ناگهان یک پیام مرموز از ناشناس اومد: «همه سکه‌ها ناپدید شدن...»\n✍️ جمله بعدی داستان رو با ریپلای بنویس!",
    "قطار سریع‌السیر وسط تونل ایستاد و فقط صدای خنده هوشنگ می‌اومد؛ وقتی چراغ‌ها روشن شد، صندلی کاپیتان خالی بود...\n✍️ با ریپلای ادامه داستان رو بساز!",
)
_OFFLINE_STORIES_EN = (
    "It was midnight when every light in the group chat flickered off, and an unknown message popped up: 'All the coins are gone...'\n✍️ Reply with the next sentence to continue the story!",
    "The express train halted inside a dark tunnel; when the lights flickered back on, the captain's hat sat alone on the table...\n✍️ Reply with the next twist!",
)


class OptionalAIClient:
    """Lightweight sync Gemini REST helper that degrades gracefully when disabled or unreachable."""

    def __init__(self, api_key: str | None = None, model: str = "gemini-2.5-flash") -> None:
        self.api_key = (api_key or "").strip() or None
        self.model = model.strip() or "gemini-2.5-flash"

    @property
    def is_enabled(self) -> bool:
        """Return True when a Gemini API key is configured."""
        return bool(self.api_key)

    def _generate(self, prompt: str) -> str | None:
        if not self.api_key:
            return None
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        try:
            resp = requests.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.85, "maxOutputTokens": 220},
                },
                timeout=12,
            )
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts") or []
            text = "".join(str(p.get("text", "")) for p in parts).strip()
            return text or None
        except Exception as exc:  # noqa: BLE001 - optional AI must never break bot
            logger.info("Optional Gemini call skipped/failed (%s); using offline template.", exc)
            return None

    def generate_roast(self, target_name: str, lang: str, *, ai_allowed: bool = True) -> str:
        """Generate a light-hearted, friendly group roast."""
        clean_lang = normalize_lang(lang)
        if ai_allowed and self.is_enabled:
            if clean_lang == "fa":
                prompt = (
                    f"یک شوخی دوستانه، بامزه، کاملاً محترمانه و مناسب جمع دوستانه (فقط ۱ تا ۲ جمله فارسی، بدون توهین) "
                    f"درباره «{target_name}» بنویس. از مارک‌داون استفاده نکن."
                )
            else:
                prompt = (
                    f"Write one short, lighthearted, friendly PG-13 group banter roast (1-2 sentences, no markdown) "
                    f"for '{target_name}'."
                )
            generated = self._generate(prompt)
            if generated:
                return generated

        templates = _OFFLINE_ROASTS_FA if clean_lang == "fa" else _OFFLINE_ROASTS_EN
        return random.choice(templates).format(name=target_name)

    def generate_story_starter(
        self,
        topic: str | None,
        lang: str,
        *,
        ai_allowed: bool = True,
    ) -> str:
        """Generate an interactive group story opening."""
        clean_lang = normalize_lang(lang)
        clean_topic = (topic or "").strip()
        if ai_allowed and self.is_enabled:
            topic_hint = f" درباره «{clean_topic}»" if clean_topic else ""
            if clean_lang == "fa":
                prompt = (
                    f"شروع یک داستان کوتاه تعاملی، هیجان‌انگیز و طنز{topic_hint} در ۲ جمله فارسی بنویس "
                    "و در پایان از اعضای گروه بخواه جمله بعدی رو بنویسند. بدون مارک‌داون."
                )
            else:
                prompt = (
                    f"Write a fun 2-sentence interactive group story opening"
                    f"{' about ' + clean_topic if clean_topic else ''}, ending with an invitation for the chat to continue it. No markdown."
                )
            generated = self._generate(prompt)
            if generated:
                return generated

        return random.choice(_OFFLINE_STORIES_FA if clean_lang == "fa" else _OFFLINE_STORIES_EN)
