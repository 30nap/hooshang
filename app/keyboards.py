"""Inline keyboards and Telegram BotCommand menu definitions."""

from __future__ import annotations

from telebot.types import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup

from app.i18n import normalize_lang, t
from app.models import GroupSettings


def get_bot_commands(lang: str = "fa") -> list[BotCommand]:
    """Return concise Telegram slash commands for the group menu."""
    if normalize_lang(lang) == "en":
        return [
            BotCommand("games", "Multiplayer games hub"),
            BotCommand("fun", "Entertainment & fortune hub"),
            BotCommand("spy", "Start Spyfall (3-10 players)"),
            BotCommand("ttt", "Start Tic-Tac-Toe (2 players)"),
            BotCommand("rps", "Rock-Paper-Scissors duel"),
            BotCommand("quiz", "Multiplayer Trivia Race"),
            BotCommand("word", "Group Word Guess"),
            BotCommand("dice", "Dice Battle with virtual coins"),
            BotCommand("tod", "Truth or Dare + Spin Bottle"),
            BotCommand("wyr", "Would You Rather poll"),
            BotCommand("fal", "Hafez poem & fortune"),
            BotCommand("riddle", "Group riddle challenge"),
            BotCommand("daily", "Claim daily coins"),
            BotCommand("profile", "Your coins, XP & win streak"),
            BotCommand("top", "Group leaderboard"),
            BotCommand("settings", "Group admin settings"),
            BotCommand("help", "How to play"),
        ]
    return [
        BotCommand("games", "منوی بازی‌های چندنفره گروه"),
        BotCommand("fun", "منوی سرگرمی، فال و چالش"),
        BotCommand("spy", "شروع بازی جاسوس (۳ تا ۱۰ نفر)"),
        BotCommand("ttt", "دوز دونفره"),
        BotCommand("rps", "دوئل سنگ-کاغذ-قیچی"),
        BotCommand("quiz", "مسابقه اطلاعات عمومی"),
        BotCommand("word", "حدس کلمه گروهی"),
        BotCommand("dice", "دوئل تاس با سکه مجازی"),
        BotCommand("tod", "جرات و حقیقت + چرخش بطری"),
        BotCommand("wyr", "دوراهی و نظرسنجی زنده"),
        BotCommand("fal", "فال حافظ و تفسیر"),
        BotCommand("riddle", "معما و چیستان گروهی"),
        BotCommand("daily", "دریافت سکه روزانه"),
        BotCommand("profile", "پروفایل و امتیازات من"),
        BotCommand("top", "جدول برترین‌های گروه"),
        BotCommand("settings", "تنظیمات ادمین گروه"),
        BotCommand("help", "راهنمای کامل ربات"),
    ]


def build_private_welcome_keyboard(
    bot_username: str | None,
    lang: str,
) -> InlineKeyboardMarkup:
    """Build private chat onboarding keyboard with 'Add to Group' button."""
    rows: list[list[InlineKeyboardButton]] = []
    if bot_username:
        rows.append(
            [
                InlineKeyboardButton(
                    t(lang, "add_to_group_btn"),
                    url=f"https://t.me/{bot_username}?startgroup=true",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton("🔮 فال حافظ" if lang == "fa" else "🔮 Hafez", callback_data="fun:fal"),
            InlineKeyboardButton("🧩 چیستان" if lang == "fa" else "🧩 Riddle", callback_data="fun:riddle"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(t(lang, "games_hub_btn"), callback_data="hub:games"),
            InlineKeyboardButton(t(lang, "help_btn"), callback_data="hub:help"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def build_group_main_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Build main group hub inline keyboard."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(t(lang, "games_hub_btn"), callback_data="hub:games"),
                InlineKeyboardButton(t(lang, "fun_hub_btn"), callback_data="hub:fun"),
            ],
            [
                InlineKeyboardButton(t(lang, "daily_btn"), callback_data="hub:daily"),
                InlineKeyboardButton(t(lang, "profile_btn"), callback_data="hub:profile"),
            ],
            [
                InlineKeyboardButton(t(lang, "leaderboard_btn"), callback_data="hub:top"),
                InlineKeyboardButton(t(lang, "settings_btn"), callback_data="hub:settings"),
            ],
        ]
    )


def build_games_hub_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Build inline selector for all 6 multiplayer games."""
    if normalize_lang(lang) == "fa":
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("🕵️ جاسوس (۳-۱۰ نفر)", callback_data="hub:game:spy"),
                    InlineKeyboardButton("❌⭕ دوز (۲ نفر)", callback_data="hub:game:ttt"),
                ],
                [
                    InlineKeyboardButton("🪨 سنگ-کاغذ-قیچی", callback_data="hub:game:rps"),
                    InlineKeyboardButton("🧠 مسابقه اطلاعات عمومی", callback_data="hub:game:quiz"),
                ],
                [
                    InlineKeyboardButton("🔤 حدس کلمه گروهی", callback_data="hub:game:word"),
                    InlineKeyboardButton("🎲 دوئل تاس (۵۰ سکه)", callback_data="hub:game:dice"),
                ],
                [
                    InlineKeyboardButton(t(lang, "fun_hub_btn"), callback_data="hub:fun"),
                    InlineKeyboardButton(t(lang, "back_btn"), callback_data="hub:main"),
                ],
            ]
        )
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🕵️ Spyfall (3-10)", callback_data="hub:game:spy"),
                InlineKeyboardButton("❌⭕ Tic-Tac-Toe (2P)", callback_data="hub:game:ttt"),
            ],
            [
                InlineKeyboardButton("🪨 RPS Duel", callback_data="hub:game:rps"),
                InlineKeyboardButton("🧠 Trivia Race", callback_data="hub:game:quiz"),
            ],
            [
                InlineKeyboardButton("🔤 Word Guess", callback_data="hub:game:word"),
                InlineKeyboardButton("🎲 Dice Battle (50)", callback_data="hub:game:dice"),
            ],
            [
                InlineKeyboardButton(t(lang, "fun_hub_btn"), callback_data="hub:fun"),
                InlineKeyboardButton(t(lang, "back_btn"), callback_data="hub:main"),
            ],
        ]
    )


def build_fun_hub_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Build inline selector for group entertainment services."""
    if normalize_lang(lang) == "fa":
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("🎭 جرات و حقیقت", callback_data="fun:tod"),
                    InlineKeyboardButton("⚖️ دوراهی زنده", callback_data="fun:wyr"),
                ],
                [
                    InlineKeyboardButton("🔮 فال حافظ", callback_data="fun:fal"),
                    InlineKeyboardButton("🍀 شانس امروز", callback_data="fun:luck"),
                ],
                [
                    InlineKeyboardButton("🧩 چیستان جایزه‌دار", callback_data="fun:riddle"),
                    InlineKeyboardButton("📖 شروع داستان", callback_data="fun:story"),
                ],
                [
                    InlineKeyboardButton(t(lang, "games_hub_btn"), callback_data="hub:games"),
                    InlineKeyboardButton(t(lang, "back_btn"), callback_data="hub:main"),
                ],
            ]
        )
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🎭 Truth or Dare", callback_data="fun:tod"),
                InlineKeyboardButton("⚖️ Would You Rather", callback_data="fun:wyr"),
            ],
            [
                InlineKeyboardButton("🔮 Hafez Fortune", callback_data="fun:fal"),
                InlineKeyboardButton("🍀 Daily Luck", callback_data="fun:luck"),
            ],
            [
                InlineKeyboardButton("🧩 Group Riddle", callback_data="fun:riddle"),
                InlineKeyboardButton("📖 Story Starter", callback_data="fun:story"),
            ],
            [
                InlineKeyboardButton(t(lang, "games_hub_btn"), callback_data="hub:games"),
                InlineKeyboardButton(t(lang, "back_btn"), callback_data="hub:main"),
            ],
        ]
    )


def build_settings_keyboard(
    group_settings: GroupSettings,
    *,
    confirm_reset: bool = False,
) -> InlineKeyboardMarkup:
    """Build group admin settings keyboard."""
    lang = normalize_lang(group_settings.language)
    reset_btn = (
        InlineKeyboardButton(t(lang, "reset_confirm_btn"), callback_data="set:reset_confirm")
        if confirm_reset
        else InlineKeyboardButton(t(lang, "reset_scores_btn"), callback_data="set:reset_ask")
    )
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(t(lang, "lang_label"), callback_data="set:lang")],
            [
                InlineKeyboardButton(
                    t(lang, "games_on" if group_settings.games_enabled else "games_off"),
                    callback_data="set:games",
                )
            ],
            [
                InlineKeyboardButton(
                    t(lang, "fun_on" if group_settings.fun_enabled else "fun_off"),
                    callback_data="set:fun",
                )
            ],
            [
                InlineKeyboardButton(
                    t(lang, "ai_on" if group_settings.ai_enabled else "ai_off"),
                    callback_data="set:ai",
                )
            ],
            [reset_btn],
            [InlineKeyboardButton(t(lang, "back_btn"), callback_data="hub:main")],
        ]
    )


def build_hafez_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Build inline refresh button for Hafez fortune."""
    label = "🔄 فال دوباره" if normalize_lang(lang) == "fa" else "🔄 Another Fortune"
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data="fun:fal_again")]])


def build_tod_circle_keyboard(poll_id: int, lang: str) -> InlineKeyboardMarkup:
    """Build interactive buttons for Truth or Dare Spin-the-Bottle circle."""
    if normalize_lang(lang) == "fa":
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("🙋 منم هستم", callback_data=f"poll:tod_join:{poll_id}"),
                    InlineKeyboardButton("🍾 چرخش بطری", callback_data=f"poll:tod_spin:{poll_id}"),
                ],
                [
                    InlineKeyboardButton("💬 حقیقت رندوم", callback_data=f"poll:tod_truth:{poll_id}"),
                    InlineKeyboardButton("🔥 جرات رندوم", callback_data=f"poll:tod_dare:{poll_id}"),
                ],
            ]
        )
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🙋 Join Circle", callback_data=f"poll:tod_join:{poll_id}"),
                InlineKeyboardButton("🍾 Spin Bottle", callback_data=f"poll:tod_spin:{poll_id}"),
            ],
            [
                InlineKeyboardButton("💬 Random Truth", callback_data=f"poll:tod_truth:{poll_id}"),
                InlineKeyboardButton("🔥 Random Dare", callback_data=f"poll:tod_dare:{poll_id}"),
            ],
        ]
    )


def build_wyr_keyboard(poll_id: int, lang: str) -> InlineKeyboardMarkup:
    """Build live voting buttons for Would You Rather."""
    a_lbl = "🅰️ گزینه اول" if normalize_lang(lang) == "fa" else "🅰️ Option A"
    b_lbl = "🅱️ گزینه دوم" if normalize_lang(lang) == "fa" else "🅱️ Option B"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(a_lbl, callback_data=f"poll:wyr:{poll_id}:A"),
                InlineKeyboardButton(b_lbl, callback_data=f"poll:wyr:{poll_id}:B"),
            ]
        ]
    )


def build_riddle_keyboard(
    poll_id: int,
    lang: str,
    *,
    solved_or_revealed: bool = False,
) -> InlineKeyboardMarkup | None:
    """Build Hint / Reveal Answer buttons for active group riddles."""
    if solved_or_revealed:
        return None
    if normalize_lang(lang) == "fa":
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("💡 راهنمایی", callback_data=f"poll:riddle_hint:{poll_id}"),
                    InlineKeyboardButton("👀 نمایش جواب", callback_data=f"poll:riddle_reveal:{poll_id}"),
                ]
            ]
        )
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("💡 Show Hint", callback_data=f"poll:riddle_hint:{poll_id}"),
                InlineKeyboardButton("👀 Reveal Answer", callback_data=f"poll:riddle_reveal:{poll_id}"),
            ]
        ]
    )
