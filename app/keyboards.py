"""Inline keyboards and Telegram BotCommand menu definitions."""

from __future__ import annotations

from typing import TYPE_CHECKING

from telebot.types import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup

from app.i18n import normalize_lang, t
from app.models import GameSession, GroupSettings, PlayerProfile
from app.utils import format_num

if TYPE_CHECKING:
    from app.games import GameRegistry


def get_bot_commands(lang: str = "fa") -> list[BotCommand]:
    """Return complete Telegram slash commands for the command menu."""
    if normalize_lang(lang) == "en":
        return [
            BotCommand("games", "Multiplayer & solo games hub"),
            BotCommand("fun", "Entertainment & fortune hub"),
            BotCommand("spy", "Spyfall (3-10 players)"),
            BotCommand("ttt", "Tic-Tac-Toe (2P or vs AI)"),
            BotCommand("rps", "Rock-Paper-Scissors duel"),
            BotCommand("quiz", "Multiplayer Trivia Race"),
            BotCommand("word", "Group Word Guess"),
            BotCommand("dice", "Dice Battle with coins"),
            BotCommand("bj", "Blackjack 21 vs Dealer"),
            BotCommand("mine", "Minefield treasure game"),
            BotCommand("code", "4-digit Codebreaker"),
            BotCommand("tod", "Truth or Dare + Spin Bottle"),
            BotCommand("wyr", "Would You Rather poll"),
            BotCommand("fal", "Hafez poem & fortune"),
            BotCommand("luck", "Daily luck meter"),
            BotCommand("riddle", "Group riddle challenge"),
            BotCommand("ship", "Compatibility check"),
            BotCommand("award", "Playful group title"),
            BotCommand("roast", "Friendly banter roast"),
            BotCommand("compliment", "Wholesome compliment"),
            BotCommand("story", "Interactive story starter"),
            BotCommand("daily", "Claim daily coins & streak"),
            BotCommand("profile", "Coins, rank, badges & stats"),
            BotCommand("top", "Group leaderboard"),
            BotCommand("shop", "Coin shop & perks"),
            BotCommand("give", "Gift coins to a member"),
            BotCommand("activegames", "Manage open games"),
            BotCommand("cancelgame", "Cancel active game"),
            BotCommand("settings", "Group admin settings"),
            BotCommand("help", "Full guide"),
        ]
    return [
        BotCommand("games", "منوی بازی‌های گروهی و تک‌نفره"),
        BotCommand("fun", "منوی سرگرمی، فال و چالش"),
        BotCommand("spy", "بازی جاسوس (۳ تا ۱۰ نفر)"),
        BotCommand("ttt", "دوز دونفره یا مقابل هوشنگ"),
        BotCommand("rps", "دوئل سنگ-کاغذ-قیچی"),
        BotCommand("quiz", "مسابقه اطلاعات عمومی"),
        BotCommand("word", "حدس کلمه گروهی"),
        BotCommand("dice", "دوئل تاس امتیازی"),
        BotCommand("bj", "بلک‌جک ۲۱"),
        BotCommand("mine", "میدان مین و گنج"),
        BotCommand("code", "رمزگشایی عدد ۴ رقمی"),
        BotCommand("tod", "جرات و حقیقت + چرخش بطری"),
        BotCommand("wyr", "نظرسنجی دوراهی زنده"),
        BotCommand("fal", "فال حافظ و تفسیر"),
        BotCommand("luck", "شانس امروز تو"),
        BotCommand("riddle", "معما و چیستان جایزه‌دار"),
        BotCommand("ship", "سنجش تفاهم"),
        BotCommand("award", "لقب ویژه امروز"),
        BotCommand("roast", "شوخی دوستانه"),
        BotCommand("compliment", "تعریف و انرژی مثبت"),
        BotCommand("story", "شروع داستان گروهی"),
        BotCommand("daily", "دریافت سکه روزانه"),
        BotCommand("profile", "پروفایل، رتبه و نشان‌ها"),
        BotCommand("top", "جدول برترین‌های گروه"),
        BotCommand("shop", "فروشگاه سکه و آیتم‌ها"),
        BotCommand("give", "هدیه دادن سکه با ریپلای"),
        BotCommand("activegames", "مشاهده بازی‌های فعال"),
        BotCommand("cancelgame", "لغو بازی باز"),
        BotCommand("settings", "تنظیمات ادمین گروه"),
        BotCommand("help", "راهنمای کامل ربات"),
    ]


def build_private_welcome_keyboard(
    bot_username: str | None,
    lang: str,
) -> InlineKeyboardMarkup:
    """Build private chat onboarding keyboard with 'Add to Group' and solo hubs."""
    clean_lang = normalize_lang(lang)
    rows: list[list[InlineKeyboardButton]] = []
    if bot_username:
        rows.append(
            [
                InlineKeyboardButton(
                    t(clean_lang, "add_to_group_btn"),
                    url=f"https://t.me/{bot_username}?startgroup=true",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(t(clean_lang, "solo_games_btn"), callback_data="hub:games"),
            InlineKeyboardButton(t(clean_lang, "fun_hub_btn"), callback_data="hub:fun"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                "🔮 فال حافظ" if clean_lang == "fa" else "🔮 Hafez",
                callback_data="fun:fal",
            ),
            InlineKeyboardButton(
                "🧩 چیستان" if clean_lang == "fa" else "🧩 Riddle",
                callback_data="fun:riddle",
            ),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(t(clean_lang, "profile_btn"), callback_data="hub:profile"),
            InlineKeyboardButton(t(clean_lang, "help_btn"), callback_data="hub:help"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def build_group_main_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Build main group hub inline keyboard."""
    clean_lang = normalize_lang(lang)
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(t(clean_lang, "games_hub_btn"), callback_data="hub:games"),
                InlineKeyboardButton(t(clean_lang, "fun_hub_btn"), callback_data="hub:fun"),
            ],
            [
                InlineKeyboardButton(t(clean_lang, "daily_btn"), callback_data="hub:daily"),
                InlineKeyboardButton(t(clean_lang, "profile_btn"), callback_data="hub:profile"),
            ],
            [
                InlineKeyboardButton(t(clean_lang, "leaderboard_btn"), callback_data="hub:top"),
                InlineKeyboardButton(t(clean_lang, "shop_btn"), callback_data="hub:shop"),
            ],
            [
                InlineKeyboardButton(t(clean_lang, "settings_btn"), callback_data="hub:settings"),
                InlineKeyboardButton(t(clean_lang, "help_btn"), callback_data="hub:help"),
            ],
        ]
    )


def build_games_hub_keyboard(
    lang: str,
    *,
    is_group: bool = True,
    bot_username: str | None = None,
) -> InlineKeyboardMarkup:
    """Build inline selector for multiplayer or solo-compatible games."""
    clean_lang = normalize_lang(lang)
    if not is_group:
        if clean_lang == "fa":
            rows = [
                [
                    InlineKeyboardButton("❌⭕ دوز (مقابل هوشنگ)", callback_data="hub:game:ttt"),
                    InlineKeyboardButton("🪨 سنگ-کاغذ-قیچی", callback_data="hub:game:rps"),
                ],
                [
                    InlineKeyboardButton("🧠 مسابقه اطلاعات", callback_data="hub:game:quiz"),
                    InlineKeyboardButton("🔤 حدس کلمه", callback_data="hub:game:word"),
                ],
                [
                    InlineKeyboardButton("🃏 بلک‌جک ۲۱", callback_data="hub:game:bj"),
                    InlineKeyboardButton("💣 میدان مین", callback_data="hub:game:mine"),
                ],
                [
                    InlineKeyboardButton("🔢 رمزگشا (فکر بکر)", callback_data="hub:game:code"),
                ],
            ]
        else:
            rows = [
                [
                    InlineKeyboardButton("❌⭕ Tic-Tac-Toe (vs AI)", callback_data="hub:game:ttt"),
                    InlineKeyboardButton("🪨 RPS Duel", callback_data="hub:game:rps"),
                ],
                [
                    InlineKeyboardButton("🧠 Trivia Race", callback_data="hub:game:quiz"),
                    InlineKeyboardButton("🔤 Word Guess", callback_data="hub:game:word"),
                ],
                [
                    InlineKeyboardButton("🃏 Blackjack 21", callback_data="hub:game:bj"),
                    InlineKeyboardButton("💣 Minefield", callback_data="hub:game:mine"),
                ],
                [
                    InlineKeyboardButton("🔢 Codebreaker", callback_data="hub:game:code"),
                ],
            ]
        if bot_username:
            rows.append(
                [
                    InlineKeyboardButton(
                        t(clean_lang, "add_to_group_btn"),
                        url=f"https://t.me/{bot_username}?startgroup=true",
                    )
                ]
            )
        rows.append([InlineKeyboardButton(t(clean_lang, "back_btn"), callback_data="hub:main")])
        return InlineKeyboardMarkup(rows)

    if clean_lang == "fa":
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("🕵️ جاسوس (۳-۱۰ نفر)", callback_data="hub:game:spy"),
                    InlineKeyboardButton("❌⭕ دوز (۲ نفر / AI)", callback_data="hub:game:ttt"),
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
                    InlineKeyboardButton("🃏 بلک‌جک ۲۱", callback_data="hub:game:bj"),
                    InlineKeyboardButton("💣 میدان مین", callback_data="hub:game:mine"),
                ],
                [
                    InlineKeyboardButton("🔢 رمزگشا (فکر بکر)", callback_data="hub:game:code"),
                    InlineKeyboardButton(t(clean_lang, "active_games_btn"), callback_data="hub:active"),
                ],
                [
                    InlineKeyboardButton(t(clean_lang, "fun_hub_btn"), callback_data="hub:fun"),
                    InlineKeyboardButton(t(clean_lang, "back_btn"), callback_data="hub:main"),
                ],
            ]
        )
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🕵️ Spyfall (3-10P)", callback_data="hub:game:spy"),
                InlineKeyboardButton("❌⭕ Tic-Tac-Toe (2P/AI)", callback_data="hub:game:ttt"),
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
                InlineKeyboardButton("🃏 Blackjack 21", callback_data="hub:game:bj"),
                InlineKeyboardButton("💣 Minefield", callback_data="hub:game:mine"),
            ],
            [
                InlineKeyboardButton("🔢 Codebreaker", callback_data="hub:game:code"),
                InlineKeyboardButton(t(clean_lang, "active_games_btn"), callback_data="hub:active"),
            ],
            [
                InlineKeyboardButton(t(clean_lang, "fun_hub_btn"), callback_data="hub:fun"),
                InlineKeyboardButton(t(clean_lang, "back_btn"), callback_data="hub:main"),
            ],
        ]
    )


def build_fun_hub_keyboard(lang: str, *, is_group: bool = True) -> InlineKeyboardMarkup:
    """Build inline selector for group or personal entertainment services."""
    clean_lang = normalize_lang(lang)
    rows: list[list[InlineKeyboardButton]] = []
    if clean_lang == "fa":
        if is_group:
            rows.append(
                [
                    InlineKeyboardButton("🎭 جرات و حقیقت", callback_data="fun:tod"),
                    InlineKeyboardButton("⚖️ دوراهی زنده", callback_data="fun:wyr"),
                ]
            )
        rows.extend(
            [
                [
                    InlineKeyboardButton("🔮 فال حافظ", callback_data="fun:fal"),
                    InlineKeyboardButton("🍀 شانس امروز", callback_data="fun:luck"),
                ],
                [
                    InlineKeyboardButton("🧩 چیستان جایزه‌دار", callback_data="fun:riddle"),
                    InlineKeyboardButton("📖 شروع داستان", callback_data="fun:story"),
                ],
                [
                    InlineKeyboardButton("🔥 شوخی دوستانه", callback_data="fun:roast"),
                    InlineKeyboardButton("💚 تعریف و انرژی مثبت", callback_data="fun:compliment"),
                ],
                [
                    InlineKeyboardButton(t(clean_lang, "games_hub_btn"), callback_data="hub:games"),
                    InlineKeyboardButton(t(clean_lang, "back_btn"), callback_data="hub:main"),
                ],
            ]
        )
        return InlineKeyboardMarkup(rows)

    if is_group:
        rows.append(
            [
                InlineKeyboardButton("🎭 Truth or Dare", callback_data="fun:tod"),
                InlineKeyboardButton("⚖️ Would You Rather", callback_data="fun:wyr"),
            ]
        )
    rows.extend(
        [
            [
                InlineKeyboardButton("🔮 Hafez Fortune", callback_data="fun:fal"),
                InlineKeyboardButton("🍀 Daily Luck", callback_data="fun:luck"),
            ],
            [
                InlineKeyboardButton("🧩 Group Riddle", callback_data="fun:riddle"),
                InlineKeyboardButton("📖 Story Starter", callback_data="fun:story"),
            ],
            [
                InlineKeyboardButton("🔥 Friendly Roast", callback_data="fun:roast"),
                InlineKeyboardButton("💚 Compliment", callback_data="fun:compliment"),
            ],
            [
                InlineKeyboardButton(t(clean_lang, "games_hub_btn"), callback_data="hub:games"),
                InlineKeyboardButton(t(clean_lang, "back_btn"), callback_data="hub:main"),
            ],
        ]
    )
    return InlineKeyboardMarkup(rows)


def build_help_keyboard(lang: str, *, active_tab: str = "games") -> InlineKeyboardMarkup:
    """Build category switcher for /help."""
    clean_lang = normalize_lang(lang)
    tabs = (
        ("games", "🎮 بازی‌ها" if clean_lang == "fa" else "🎮 Games"),
        ("fun", "🎭 سرگرمی" if clean_lang == "fa" else "🎭 Fun"),
        ("economy", "🪙 اقتصاد و ادمین" if clean_lang == "fa" else "🪙 Economy & Admin"),
    )
    row = [
        InlineKeyboardButton(
            f"• {label} •" if key == active_tab else label,
            callback_data=f"hub:help:{key}",
        )
        for key, label in tabs
    ]
    return InlineKeyboardMarkup([row, [InlineKeyboardButton(t(clean_lang, "back_btn"), callback_data="hub:main")]])


def build_leaderboard_keyboard(lang: str, *, active_tab: str = "xp") -> InlineKeyboardMarkup:
    """Build sort tabs for /top leaderboard."""
    clean_lang = normalize_lang(lang)
    tabs = (
        ("xp", "🏅 XP"),
        ("coins", "🪙 سکه" if clean_lang == "fa" else "🪙 Coins"),
        ("streak", "🔥 رکورد" if clean_lang == "fa" else "🔥 Streak"),
        ("wins", "🎯 بردها" if clean_lang == "fa" else "🎯 Wins"),
    )
    row = [
        InlineKeyboardButton(
            f"• {label}" if key == active_tab else label,
            callback_data=f"hub:top:{key}",
        )
        for key, label in tabs
    ]
    return InlineKeyboardMarkup([row])


def build_shop_keyboard(profile: PlayerProfile, lang: str) -> InlineKeyboardMarkup:
    """Build inline purchase/equip buttons for the group coin shop."""
    from app.services.economy import SHOP_ITEMS

    clean_lang = normalize_lang(lang)
    owned_badges = set(profile.get_badges())
    rows: list[list[InlineKeyboardButton]] = []
    for item in SHOP_ITEMS:
        name = item.name_fa if clean_lang == "fa" else item.name_en
        if item.kind == "title" and item.key in owned_badges:
            if profile.equipped_title == item.key:
                suffix = " ✅ (فعال)" if clean_lang == "fa" else " ✅ (Equipped)"
            else:
                suffix = " 🔘 (انتخاب)" if clean_lang == "fa" else " 🔘 (Equip)"
        elif item.key == "streak_shield" and profile.streak_shield:
            suffix = " ✅ (دارید)" if clean_lang == "fa" else " ✅ (Active)"
        else:
            price_str = format_num(item.price, clean_lang)
            suffix = f" — {price_str} 🪙"
        rows.append([InlineKeyboardButton(f"{name}{suffix}", callback_data=f"shop:buy:{item.key}")])

    rows.append([InlineKeyboardButton(t(clean_lang, "back_btn"), callback_data="hub:main")])
    return InlineKeyboardMarkup(rows)


def build_settings_keyboard(
    group_settings: GroupSettings,
    *,
    confirm_reset: bool = False,
) -> InlineKeyboardMarkup:
    """Build group admin settings keyboard."""
    lang = normalize_lang(group_settings.language)
    timeout_val = getattr(group_settings, "turn_timeout_seconds", 90) or 90

    rows: list[list[InlineKeyboardButton]] = [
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
        [
            InlineKeyboardButton(
                t(lang, "timeout_label", seconds=format_num(timeout_val, lang)),
                callback_data="set:timeout",
            )
        ],
    ]
    if confirm_reset:
        rows.append(
            [
                InlineKeyboardButton(t(lang, "reset_confirm_btn"), callback_data="set:reset_confirm"),
                InlineKeyboardButton(t(lang, "reset_cancel_btn"), callback_data="set:reset_cancel"),
            ]
        )
    else:
        rows.append([InlineKeyboardButton(t(lang, "reset_scores_btn"), callback_data="set:reset_ask")])
    rows.append([InlineKeyboardButton(t(lang, "back_btn"), callback_data="hub:main")])
    return InlineKeyboardMarkup(rows)


def build_active_games_keyboard(
    open_games: list[GameSession],
    registry: GameRegistry,
    lang: str,
) -> InlineKeyboardMarkup:
    """Build cancel buttons for each currently open game in a group."""
    clean_lang = normalize_lang(lang)
    rows: list[list[InlineKeyboardButton]] = []
    for gs in open_games:
        engine = registry.get(gs.game_type)
        title = engine.title(clean_lang) if engine else gs.game_type
        lbl = f"🗑 لغو {title} (#{format_num(gs.id, clean_lang)})" if clean_lang == "fa" else f"🗑 Cancel {title} (#{gs.id})"
        rows.append([InlineKeyboardButton(lbl, callback_data=f"g:{gs.id}:cancel")])
    rows.append([InlineKeyboardButton(t(clean_lang, "games_hub_btn"), callback_data="hub:games")])
    return InlineKeyboardMarkup(rows)


def build_hafez_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Build inline refresh button for Hafez fortune."""
    label = "🔄 فال دوباره" if normalize_lang(lang) == "fa" else "🔄 Another Fortune"
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data="fun:fal_again")]])


def build_luck_keyboard(lang: str, *, can_reroll: bool = False) -> InlineKeyboardMarkup | None:
    """Build optional luck-reroll button when player owns a luck charm token."""
    if not can_reroll:
        return None
    label = "🔮 استفاده از مهره شانس (تست دوباره)" if normalize_lang(lang) == "fa" else "🔮 Use Luck Charm (Reroll)"
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data="fun:luck_reroll")]])


def build_tod_circle_keyboard(
    poll_id: int,
    lang: str,
    *,
    selected_name: str | None = None,
    closed: bool = False,
) -> InlineKeyboardMarkup | None:
    """Build interactive buttons for Truth or Dare Spin-the-Bottle circle."""
    if closed:
        return None
    clean_lang = normalize_lang(lang)
    if clean_lang == "fa":
        rows = [
            [
                InlineKeyboardButton("🙋 عضویت", callback_data=f"poll:tod_join:{poll_id}"),
                InlineKeyboardButton("🚪 خروج", callback_data=f"poll:tod_leave:{poll_id}"),
                InlineKeyboardButton("🍾 چرخش بطری", callback_data=f"poll:tod_spin:{poll_id}"),
            ],
            [
                InlineKeyboardButton(
                    f"💬 حقیقت ({selected_name[:12]})" if selected_name else "💬 حقیقت تصادفی",
                    callback_data=f"poll:tod_truth:{poll_id}",
                ),
                InlineKeyboardButton(
                    f"🔥 جرات ({selected_name[:12]})" if selected_name else "🔥 جرات تصادفی",
                    callback_data=f"poll:tod_dare:{poll_id}",
                ),
            ],
            [InlineKeyboardButton("🔒 بستن حلقه", callback_data=f"poll:tod_close:{poll_id}")],
        ]
        return InlineKeyboardMarkup(rows)

    rows = [
        [
            InlineKeyboardButton("🙋 Join", callback_data=f"poll:tod_join:{poll_id}"),
            InlineKeyboardButton("🚪 Leave", callback_data=f"poll:tod_leave:{poll_id}"),
            InlineKeyboardButton("🍾 Spin Bottle", callback_data=f"poll:tod_spin:{poll_id}"),
        ],
        [
            InlineKeyboardButton(
                f"💬 Truth ({selected_name[:12]})" if selected_name else "💬 Random Truth",
                callback_data=f"poll:tod_truth:{poll_id}",
            ),
            InlineKeyboardButton(
                f"🔥 Dare ({selected_name[:12]})" if selected_name else "🔥 Random Dare",
                callback_data=f"poll:tod_dare:{poll_id}",
            ),
        ],
        [InlineKeyboardButton("🔒 Close Circle", callback_data=f"poll:tod_close:{poll_id}")],
    ]
    return InlineKeyboardMarkup(rows)


def build_wyr_keyboard(poll_id: int, lang: str, *, closed: bool = False) -> InlineKeyboardMarkup:
    """Build live voting and next/close buttons for Would You Rather."""
    clean_lang = normalize_lang(lang)
    if closed:
        nxt = "🔄 دوراهی بعدی" if clean_lang == "fa" else "🔄 Next Dilemma"
        return InlineKeyboardMarkup([[InlineKeyboardButton(nxt, callback_data="fun:wyr")]])

    a_lbl = "🅰️ گزینه اول" if clean_lang == "fa" else "🅰️ Option A"
    b_lbl = "🅱️ گزینه دوم" if clean_lang == "fa" else "🅱️ Option B"
    nxt_lbl = "🔄 سوال بعدی" if clean_lang == "fa" else "🔄 Next"
    close_lbl = "🔒 بستن" if clean_lang == "fa" else "🔒 Close"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(a_lbl, callback_data=f"poll:wyr:{poll_id}:A"),
                InlineKeyboardButton(b_lbl, callback_data=f"poll:wyr:{poll_id}:B"),
            ],
            [
                InlineKeyboardButton(nxt_lbl, callback_data="fun:wyr"),
                InlineKeyboardButton(close_lbl, callback_data=f"poll:wyr_close:{poll_id}"),
            ],
        ]
    )


def build_riddle_keyboard(
    poll_id: int,
    lang: str,
    *,
    solved_or_revealed: bool = False,
) -> InlineKeyboardMarkup:
    """Build Hint / Reveal Answer or Next Riddle buttons for group riddles."""
    clean_lang = normalize_lang(lang)
    if solved_or_revealed:
        nxt = "🔄 چیستان بعدی" if clean_lang == "fa" else "🔄 Next Riddle"
        return InlineKeyboardMarkup([[InlineKeyboardButton(nxt, callback_data="fun:riddle")]])
    if clean_lang == "fa":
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
