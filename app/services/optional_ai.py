"""Optional synchronous Gemini REST integration with rich offline fallbacks."""

from __future__ import annotations

import logging
import random

import requests

from app.i18n import normalize_lang

logger = logging.getLogger(__name__)

_OFFLINE_ROASTS_FA = (
    "{name} از بس آنلاینه، دیگه مودم خونه هم برای ریستارت شدن ازش اجازه می‌گیره! 📶",
    "{name} همونیه که در بازی جاسوس همه‌چیز را لو می‌ده و بعد می‌گه «فقط داشتم تست می‌کردم»! 🕵️",
    "سرعت تصمیم‌گیری {name} در دوراهی طوریه که آدم فکر می‌کنه اینترنت قطع شده! 😅",
    "{name} اگر سکه‌هاش در دنیای واقعی بود، الان باز هم می‌گفت کیف پولم جا مونده! 🪙",
    "{name} حتی وقتی شهروند عادیه، طوری مشکوک سؤال می‌پرسه که کل گروه بهش رأی می‌دن! 👀",
    "می‌گن {name} یک‌بار در سنگ-کاغذ-قیچی با آینه مساوی شده و درخواست وقت اضافه کرده! 🪨",
    "{name} فقط برای اینکه جایزه روزانه رو نگیره دیر میاد... نه ببخشید، سر ساعت اونجاست! ⏰",
    "وقتی {name} وارد چیستان می‌شه، معما خودش جواب را لو می‌ده تا زودتر بره! 🧩",
    "کل استراتژی {name} در دوز اینه که حریف رو با خنده حواس‌پرت کنه! ❌⭕",
    "{name} از هر ۱۰ جمله چتش، ۹ تاش استیکر و یکیش «حالا چی بازی کنیم؟» هست! 💬",
    "می‌گن ساعت بیولوژیک {name} با ساعت گروه تنظیم می‌شه، نه طلوع خورشید! 🌙",
    "هوشنگ رسماً اعلام کرد {name} پرانرژی‌ترین رقیب تمام ادوار گروه است... البته فقط وقتی می‌بره! 🔥",
)
_OFFLINE_ROASTS_EN = (
    "{name} is online so often that the home Wi-Fi router asks them for permission first! 📶",
    "{name} is definitely the player who acts suspicious even when they aren't the Spy! 🕵️",
    "{name}'s decision speed in trivia is powered by vintage dial-up internet 😅",
    "If {name}'s Hooshang coins were real money, they'd STILL forget their wallet! 🪙",
    "{name} asks such shady questions in Spyfall that even the Spy votes for them! 👀",
    "Legend says {name} once tied against a mirror in Rock-Paper-Scissors and demanded a rematch! 🪨",
    "{name} doesn't just chase the leaderboard — {name} refreshes /top every ten minutes! 🏆",
    "Even when {name} knows the riddle answer, they wait just to build dramatic tension! 🧩",
    "{name}'s Tic-Tac-Toe strategy is 10% tactics and 90% psychological warfare! ❌⭕",
    "Half of {name}'s messages are stickers and the other half are 'start a game!' 💬",
    "{name}'s sleep schedule runs purely on group chat notifications! 🌙",
    "Hooshang officially certifies {name} as the boldest trash-talker... right until round two! 🔥",
)

_OFFLINE_COMPLIMENTS_FA = (
    "حضور {name} در گروه دقیقاً مثل اولین لیوان چای تازه دم وسط یک روز شلوغه! ☕✨",
    "{name} از آن آدم‌هایی است که حتی وقتی می‌بازد هم حال‌وهوای جمع را عالی نگه می‌دارد! 🌟",
    "اگر این گروه یک ستون ثابت برای انرژی مثبت داشته باشد، بی‌شک {name} است! 💚",
    "{name} ترکیبی کمیاب از هوش، خوش‌ذوقی و رفاقت واقعی است! 👏",
    "هر جمعی با بودن {name} گرم‌تر، شادتر و بامزه‌تر می‌شود! 🎉",
    "به {name} باید نشان افتخار داد؛ همیشه حضورش حس خوبی به چت می‌آورد! 🏅",
    "چه در بازی‌های فکری و چه در گپ‌وگفت، خلاقیت {name} همیشه می‌درخشد! 💡",
    "{name} از آن دوست‌هایی است که همیشه می‌شود روی خنده و همراهی‌اش حساب کرد! 🤝",
    "با وجود {name} هیچ‌وقت حوصله این گروه سر نمی‌رود! 🚀",
    "امروز هم یادآوری می‌کنیم که {name} یکی از بهترین اعضای این جمع است! 🌈",
)
_OFFLINE_COMPLIMENTS_EN = (
    "Having {name} in this chat is like a warm cup of tea on a chaotic day! ☕✨",
    "{name} brings great vibes even during the fiercest group games! 🌟",
    "If this group had a battery for good energy, {name} would power half the server! 💚",
    "{name} is a rare mix of sharp wit, kindness, and top-tier banter! 👏",
    "Every conversation instantly gets livelier the moment {name} drops in! 🎉",
    "Gold star for {name} — effortlessly making the group feel welcoming! 🏅",
    "Whether it's trivia or banter, {name}'s creativity always stands out! 💡",
    "{name} is the friend everyone hopes joins the lobby first! 🤝",
    "With {name} around, this chat is never dull for a single minute! 🚀",
    "Daily reminder: {name} is genuinely one of the coolest people here! 🌈",
)

_OFFLINE_STORIES_FA = (
    "نیمه‌شب بود و تمام چراغ‌های گروه خاموش شده بود که ناگهان پیام مرموزی از یک ناشناس آمد: «همه سکه‌های خزانه ناپدید شدند...»\n✍️ جمله بعدی داستان را با ریپلای بنویس!",
    "قطار سریع‌السیر وسط تونل متوقف شد و فقط صدای خنده هوشنگ به گوش می‌رسید؛ وقتی چراغ‌ها روشن شد، کلاه کاپیتان خالی روی میز بود...\n✍️ با ریپلای ادامه داستان را بساز!",
    "در باز شد و بسته‌ای بدون نام وسط اتاق افتاد؛ رویش فقط نوشته شده بود: «تا ۵ دقیقه دیگر یکی از اعضای این گروه راز بزرگی را لو می‌دهد»...\n✍️ ادامه ماجرا با تو! ریپلای کن:",
    "ساعت ۱۲ شب صدای تیک‌تاک عجیبی از داخل چت آمد و صفحه گوشی همه سبز شد؛ فقط یک نقشه گنج با نام سه عضو گروه روی صفحه بود...\n✍️ با ریپلای داستان را جلو ببر!",
    "کشتی بادبانی وسط مه غلیظ به جزیره‌ای رسید که روی هیچ نقشه‌ای نبود؛ روی ساحل رد پای تازه و یک فنجان قهوه گرم دیده می‌شد...\n✍️ صحنه بعدی را با ریپلای بنویس!",
    "در آزمایشگاه مخفی، دانشمند ارشد آخرین قطره محلول را اضافه کرد که ناگهان ربات گروه شروع به شعر گفتن کرد...\n✍️ ادامه این داستان عجیب را با ریپلای بنویس!",
    "هواپیما از میان ابرهای بنفش عبور کرد و برج مراقبت پیامی فرستاد: «شما ۳۰ سال جلوتر فرود آمده‌اید!»...\n✍️ جمله بعدی را با ریپلای اضافه کن!",
    "برنده مسابقه بزرگ وقتی در صندوق طلایی را باز کرد، به جای سکه فقط یک کلید نقره‌ای و یک آدرس عجیب پیدا کرد...\n✍️ با ریپلای ادامه داستان را روایت کن!",
)
_OFFLINE_STORIES_EN = (
    "It was midnight when every light in the group chat flickered off, and an unknown message popped up: 'All the vault coins are gone...'\n✍️ Reply with the next sentence to continue the story!",
    "The express train halted inside a dark tunnel; when the lights flickered back on, the captain's hat sat alone on the table...\n✍️ Reply with the next twist!",
    "An unmarked parcel slid under the door with a single note attached: 'In five minutes, someone in this chat will reveal a secret'...\n✍️ Reply to write what happens next!",
    "At 12:00 sharp, every screen in the room flashed green, revealing an ancient treasure map naming three people from this group...\n✍️ Continue the adventure by replying!",
    "Through thick ocean fog, the ship drifted onto an island missing from every chart — and on the shore sat a warm cup of espresso...\n✍️ Reply with the next scene!",
    "Inside the underground lab, the lead scientist added one last drop, and suddenly the group bot began reciting ancient poetry...\n✍️ Reply to continue this wild plot!",
    "The flight broke through violet clouds as air traffic control crackled in: 'Welcome aboard — you've landed thirty years in the future.'...\n✍️ Reply with the next line!",
    "When the tournament champion unlocked the golden chest, inside lay only a silver key and a coordinate in the mountains...\n✍️ Reply to keep the story rolling!",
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
                    "generationConfig": {"temperature": 0.85, "maxOutputTokens": 240},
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
        """Generate a lighthearted, friendly group roast."""
        clean_lang = normalize_lang(lang)
        if ai_allowed and self.is_enabled:
            if clean_lang == "fa":
                prompt = (
                    f"یک شوخی دوستانه، بامزه، کاملاً محترمانه و مناسب جمع دوستانه (فقط ۱ تا ۲ جمله فارسی، بدون توهین و بدون مارک‌داون) "
                    f"درباره «{target_name}» بنویس."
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

    def generate_compliment(self, target_name: str, lang: str, *, ai_allowed: bool = True) -> str:
        """Generate a warm, uplifting compliment for a group member."""
        clean_lang = normalize_lang(lang)
        if ai_allowed and self.is_enabled:
            if clean_lang == "fa":
                prompt = (
                    f"یک تعریف صمیمی، خلاقانه و انرژی‌بخش (۱ تا ۲ جمله فارسی، بدون مارک‌داون) "
                    f"برای «{target_name}» در یک گروه دوستانه بنویس."
                )
            else:
                prompt = (
                    f"Write one warm, witty, genuine compliment (1-2 sentences, no markdown) "
                    f"for '{target_name}' in a friendly group chat."
                )
            generated = self._generate(prompt)
            if generated:
                return generated

        templates = _OFFLINE_COMPLIMENTS_FA if clean_lang == "fa" else _OFFLINE_COMPLIMENTS_EN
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
                    f"شروع یک داستان کوتاه تعاملی، هیجان‌انگیز و جذاب{topic_hint} در ۲ جمله فارسی بنویس "
                    "و در پایان از اعضای گروه بخواه جمله بعدی را با ریپلای بنویسند. بدون مارک‌داون."
                )
            else:
                prompt = (
                    f"Write a fun 2-sentence interactive group story opening"
                    f"{' about ' + clean_topic if clean_topic else ''}, ending with an invitation for the chat to continue it by replying. No markdown."
                )
            generated = self._generate(prompt)
            if generated:
                return generated

        return random.choice(_OFFLINE_STORIES_FA if clean_lang == "fa" else _OFFLINE_STORIES_EN)
