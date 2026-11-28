"""Lightweight bilingual (Persian / English) localization strings and helpers."""

from __future__ import annotations

from typing import Any

SUPPORTED_LANGUAGES = ("fa", "en")

STRINGS: dict[str, dict[str, str]] = {
    "fa": {
        "welcome_private": (
            "سلام! من <b>هوشنگ</b> هستم؛ ربات بازی و سرگرمی گروهی 🎉\n\n"
            "من رو به گروه خودت اضافه کن تا با هم بازی‌های چندنفره و کلی سرگرمی جذاب تجربه کنید:\n"
            "• 🕵️ بازی جاسوس (Spyfall)\n"
            "• ❌⭕ دوز دو نفره\n"
            "• 🪨📄✂️ دوئل سنگ-کاغذ-قیچی\n"
            "• 🧠 مسابقه اطلاعات عمومی\n"
            "• 🔤 حدس کلمه گروهی\n"
            "• 🎲 دوئل تاس با سکه مجازی\n"
            "• 🎭 جرات و حقیقت، دوراهی، فال حافظ، چیستان، شانس و امتیاز!\n\n"
            "💡 نکته مهم برای ادمین‌ها: برای بازی‌هایی که جواب متنی دارن، تو @BotFather گزینه Group Privacy رو روی Disable بذار یا روی پیام ربات ریپلای کن!"
        ),
        "welcome_group": (
            "سلام به همه بچه‌های گروه! من <b>هوشنگ</b> هستم 🎉\n"
            "آماده‌ام گروه رو بترکونیم! برای شروع از دکمه‌های زیر یکی رو انتخاب کن یا بزن /games و /fun 👇"
        ),
        "add_to_group_btn": "➕ افزودن به گروه",
        "games_hub_btn": "🎮 مرکز بازی‌ها",
        "fun_hub_btn": "🎭 سرگرمی و فال",
        "profile_btn": "👤 پروفایل من",
        "leaderboard_btn": "🏆 برترین‌ها",
        "daily_btn": "🎁 سکه روزانه",
        "settings_btn": "⚙️ تنظیمات گروه",
        "help_btn": "📖 راهنما",
        "back_btn": "⬅️ بازگشت",
        "games_hub_title": (
            "🎮 <b>مرکز بازی‌های چندنفره هوشنگ</b>\n"
            "یکی از بازی‌های زیر رو انتخاب کن تا لابی تو گروه باز بشه:"
        ),
        "fun_hub_title": (
            "🎭 <b>سرگرمی‌های گروهی هوشنگ</b>\n"
            "حال و هوای گروه رو عوض کن! یکی رو بزن:"
        ),
        "help_text": (
            "📖 <b>راهنمای سریع هوشنگ (ربات سرگرمی گروه)</b>\n\n"
            "🎮 <b>دستورهای بازی‌ها:</b>\n"
            "• /games — منوی کامل بازی‌ها\n"
            "• /spy — بازی جاسوس (۳ تا ۱۰ نفر)\n"
            "• /ttt — دوز دونفره (روی پیام حریف ریپلای کن یا لابی باز بساز)\n"
            "• /rps — دوئل سنگ-کاغذ-قیچی (۳ دستی)\n"
            "• /quiz — مسابقه اطلاعات عمومی چندنفره\n"
            "• /word — حدس کلمه گروهی\n"
            "• /dice [مبلغ] — دوئل تاس امتیازی (پیش‌فرض ۵۰ سکه)\n"
            "• /cancelgame — لغو بازی باز فعلی (سازنده یا ادمین)\n\n"
            "🎭 <b>سرگرمی و امتیاز:</b>\n"
            "• /fun — منوی سرگرمی‌ها\n"
            "• /tod — جرات و حقیقت + چرخش بطری\n"
            "• /wyr — دوراهی و نظرسنجی زنده\n"
            "• /fal — فال حافظ با تفسیر\n"
            "• /luck — شانس امروز تو\n"
            "• /riddle — معما و چیستان جایزه‌دار\n"
            "• /ship — درصد تفاهم (با ریپلای یا اسم)\n"
            "• /award — لقب طنز امروز (با ریپلای)\n"
            "• /daily — دریافت سکه روزانه\n"
            "• /profile — امتیاز، سطح و رکورد تو\n"
            "• /top — جدول برترین‌های گروه\n"
            "• /settings — تنظیمات ادمین گروه"
        ),
        "group_only": "این دستور برای گروه‌ها طراحی شده! من رو به یه گروه اضافه کن و اونجا امتحان کن 😊",
        "admin_only": "⛔ فقط ادمین‌های گروه می‌تونن تنظیمات رو تغییر بدن.",
        "games_disabled": "⛔ بازی‌ها توسط ادمین در این گروه غیرفعال شده اند.",
        "fun_disabled": "⛔ بخش سرگرمی توسط ادمین در این گروه غیرفعال شده است.",
        "game_already_active": "⚠️ همین الان یک بازی از این نوع در گروه بازه! می‌تونی با /cancelgame (توسط سازنده یا ادمین) ببندیش یا همون رو بازی کنی.",
        "no_active_games": "الان بازی فعالی تو این گروه نیست 🤷‍♂️ با /games یکی بساز!",
        "game_cancelled_ok": "🗑 بازی لغو شد و اگه سکه‌ای کم شده بود برگشت داده شد.",
        "not_allowed_cancel": "⛔ فقط سازنده بازی یا ادمین گروه می‌تونه بازی رو لغو کنه.",
        "settings_title": "⚙️ <b>تنظیمات گروه</b>\nاینجا می‌تونی امکانات هوشنگ رو برای این گروه مدیریت کنی:",
        "lang_label": "🌐 زبان ربات: فارسی (FA)",
        "games_on": "🎮 بازی‌های گروهی: روشن ✅",
        "games_off": "🎮 بازی‌های گروهی: خاموش ❌",
        "fun_on": "🎭 سرگرمی و فال: روشن ✅",
        "fun_off": "🎭 سرگرمی و فال: خاموش ❌",
        "ai_on": "🤖 میزبان هوشمند AI: روشن ✅",
        "ai_off": "🤖 میزبان هوشمند AI: خاموش ❌",
        "reset_scores_btn": "🗑 ریست امتیازات گروه",
        "reset_confirm_btn": "⚠️ بله، مطمئنم! همه امتیازات پاک شه",
        "scores_reset_done": "🧹 همه امتیازات و سکه‌های این گروه از نو صفر شد!",
        "daily_claimed": "🎁 جایزه روزانه دریافت شد!\n+{coins} سکه 🪙 (موجودی جدید: {balance} سکه)\nفردا هم سر بزن!",
        "daily_already": "⏳ امروز جایزه روزانه‌ت رو گرفتی! حدود {hours} ساعت و {minutes} دقیقه دیگه برگرد.",
        "profile_card": (
            "👤 <b>پروفایل {name}</b>\n\n"
            "🏅 سطح: <b>{level}</b> ({xp} XP)\n"
            "🪙 سکه‌ها: <b>{coins}</b>\n"
            "🎮 بازی‌ها: <b>{played}</b> | 🏆 بردها: <b>{won}</b> ({win_rate}%)\n"
            "🔥 برد متوالی فعلی: <b>{streak}</b> | ⭐ بهترین رکورد: <b>{best_streak}</b>"
        ),
        "leaderboard_empty": "🏆 هنوز هیچ امتیازی تو این گروه ثبت نشده! با /games یا /daily شروع کن.",
        "leaderboard_title": "🏆 <b>برترین بازیکنان این گروه</b>\n\n",
        "error_generic": "😅 یه خطای کوچیک پیش اومد. یه لحظه دیگه دوباره امتحان کن!",
    },
    "en": {
        "welcome_private": (
            "Hey! I'm <b>Hooshang</b> — your multiplayer group game & entertainment bot 🎉\n\n"
            "Add me to any Telegram group to unlock multiplayer games & party vibes:\n"
            "• 🕵️ Spyfall\n"
            "• ❌⭕ Tic-Tac-Toe\n"
            "• 🪨📄✂️ Rock-Paper-Scissors Duel\n"
            "• 🧠 Multiplayer Quiz Race\n"
            "• 🔤 Group Word Guess\n"
            "• 🎲 Virtual-Coin Dice Battle\n"
            "• 🎭 Truth or Dare, Would You Rather, Hafez Fortune, Riddles, Luck & Leaderboards!\n\n"
            "💡 Admin tip: For text-reply games, disable Group Privacy in @BotFather or reply directly to the bot's messages."
        ),
        "welcome_group": (
            "Hey everyone! I'm <b>Hooshang</b> 🎉\n"
            "Ready to liven up the chat! Pick an option below or try /games and /fun 👇"
        ),
        "add_to_group_btn": "➕ Add to Group",
        "games_hub_btn": "🎮 Group Games",
        "fun_hub_btn": "🎭 Fun & Fortune",
        "profile_btn": "👤 My Profile",
        "leaderboard_btn": "🏆 Leaderboard",
        "daily_btn": "🎁 Daily Coins",
        "settings_btn": "⚙️ Group Settings",
        "help_btn": "📖 Help",
        "back_btn": "⬅️ Back",
        "games_hub_title": (
            "🎮 <b>Hooshang Multiplayer Games</b>\n"
            "Pick a game below to open a lobby in this group:"
        ),
        "fun_hub_title": (
            "🎭 <b>Hooshang Group Entertainment</b>\n"
            "Spark some fun in the chat — pick an activity:"
        ),
        "help_text": (
            "📖 <b>Hooshang Quick Guide</b>\n\n"
            "🎮 <b>Multiplayer Games:</b>\n"
            "• /games — Open games menu\n"
            "• /spy — Spyfall (3–10 players)\n"
            "• /ttt — Tic-Tac-Toe (2 players)\n"
            "• /rps — Rock-Paper-Scissors Duel (Best of 3)\n"
            "• /quiz — Multiplayer Trivia Race\n"
            "• /word — Group Word Guess\n"
            "• /dice [bet] — Dice Battle (default 50 coins)\n"
            "• /cancelgame — Cancel active game (creator or admin)\n\n"
            "🎭 <b>Entertainment & Economy:</b>\n"
            "• /fun — Fun hub\n"
            "• /tod — Truth or Dare + Spin the Bottle\n"
            "• /wyr — Would You Rather live poll\n"
            "• /fal — Hafez Poem & Fortune\n"
            "• /luck — Daily luck meter\n"
            "• /riddle — Group riddle with coin prize\n"
            "• /ship — Compatibility check (reply or mention)\n"
            "• /award — Fun daily group title (reply)\n"
            "• /daily — Claim daily coins\n"
            "• /profile — Your stats & level\n"
            "• /top — Group leaderboard\n"
            "• /settings — Admin settings"
        ),
        "group_only": "This command is designed for groups! Add me to a group chat and try it there 😊",
        "admin_only": "⛔ Only group admins can change these settings.",
        "games_disabled": "⛔ Group games are currently disabled by an admin.",
        "fun_disabled": "⛔ Entertainment features are currently disabled by an admin.",
        "game_already_active": "⚠️ A game of this type is already open here! Finish it or use /cancelgame.",
        "no_active_games": "No active games are running right now 🤷‍♂️ Start one with /games!",
        "game_cancelled_ok": "🗑 Game cancelled and any entry coins were refunded.",
        "not_allowed_cancel": "⛔ Only the game creator or a group admin can cancel this game.",
        "settings_title": "⚙️ <b>Group Settings</b>\nManage Hooshang's features and language for this chat:",
        "lang_label": "🌐 Language: English (EN)",
        "games_on": "🎮 Group Games: ON ✅",
        "games_off": "🎮 Group Games: OFF ❌",
        "fun_on": "🎭 Fun & Fortune: ON ✅",
        "fun_off": "🎭 Fun & Fortune: OFF ❌",
        "ai_on": "🤖 AI Party Host: ON ✅",
        "ai_off": "🤖 AI Party Host: OFF ❌",
        "reset_scores_btn": "🗑 Reset Group Scores",
        "reset_confirm_btn": "⚠️ Confirm Reset All Scores",
        "scores_reset_done": "🧹 All coins and XP in this group have been reset.",
        "daily_claimed": "🎁 Daily reward claimed!\n+{coins} coins 🪙 (Balance: {balance} coins)\nCome back tomorrow!",
        "daily_already": "⏳ You already claimed today's bonus! Come back in {hours}h {minutes}m.",
        "profile_card": (
            "👤 <b>{name}'s Profile</b>\n\n"
            "🏅 Level: <b>{level}</b> ({xp} XP)\n"
            "🪙 Coins: <b>{coins}</b>\n"
            "🎮 Played: <b>{played}</b> | 🏆 Won: <b>{won}</b> ({win_rate}%)\n"
            "🔥 Win Streak: <b>{streak}</b> | ⭐ Best Streak: <b>{best_streak}</b>"
        ),
        "leaderboard_empty": "🏆 No scores recorded in this group yet! Start with /games or /daily.",
        "leaderboard_title": "🏆 <b>Group Leaderboard</b>\n\n",
        "error_generic": "😅 Something went wrong. Please try again in a moment!",
    },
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
