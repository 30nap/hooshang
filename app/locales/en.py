"""English (en) localization strings for Hooshang bot."""

from __future__ import annotations

EN_STRINGS: dict[str, str] = {
    "welcome_private": (
        "Hey there! I'm <b>Hooshang</b> — your multiplayer group game & entertainment bot 🎉\n\n"
        "Add me to any Telegram group to unlock multiplayer games, economy, and party fun:\n"
        "• 🕵️ <b>Spyfall</b> — hidden roles, discussion, location list & voting\n"
        "• ❌⭕ <b>Tic-Tac-Toe</b> & 🪨 <b>Rock-Paper-Scissors</b> (with bets or vs Hooshang AI)\n"
        "• 🧠 <b>Trivia Race</b> & 🔤 <b>Group Word Guess</b>\n"
        "• 🎲 <b>Dice Battle</b>, 🃏 <b>Blackjack 21</b>, 💣 <b>Minefield</b> & 🔢 <b>Codebreaker</b>\n"
        "• 🎭 <b>Truth or Dare</b>, ⚖️ <b>Would You Rather</b>, 🔮 <b>Hafez Fortune</b>, 🧩 <b>Riddles</b>, 🛍 <b>Shop</b> & 🏆 <b>Leaderboards</b>!\n\n"
        "💡 <i>You can also test solo games, Hafez fortunes, daily luck, and riddles right here in DM!</i>\n"
        "⚙️ Admin tip: For text-reply games (like Word Guess or Codebreaker), either disable Group Privacy in @BotFather or reply directly to the bot's message."
    ),
    "welcome_group": (
        "Hey everyone! I'm <b>Hooshang</b> 🎉\n"
        "Ready to spark some energy in this chat! Pick a menu below or send /games and /fun 👇"
    ),
    "add_to_group_btn": "➕ Add to Group",
    "games_hub_btn": "🎮 Group Games",
    "solo_games_btn": "🎯 Solo Games",
    "fun_hub_btn": "🎭 Fun & Fortune",
    "profile_btn": "👤 My Profile",
    "leaderboard_btn": "🏆 Leaderboard",
    "daily_btn": "🎁 Daily Coins",
    "shop_btn": "🛍 Shop",
    "settings_btn": "⚙️ Group Settings",
    "help_btn": "📖 Help",
    "back_btn": "⬅️ Back",
    "active_games_btn": "🕹 Active Games",
    "games_hub_title": (
        "🎮 <b>Hooshang Game Hub</b>\n"
        "Choose a game below to open a lobby right in this group:"
    ),
    "games_hub_private_title": (
        "🎯 <b>Hooshang Solo & AI Games</b>\n"
        "You can play any of these solo or against Hooshang right here! For full group games like Spyfall or Dice Battle, add me to a group chat 👇"
    ),
    "fun_hub_title": (
        "🎭 <b>Hooshang Entertainment Hub</b>\n"
        "Liven up the conversation — pick an activity below:"
    ),
    "help_games": (
        "📖 <b>Hooshang Guide — Part 1: Games</b>\n\n"
        "• /games (or /play) — Full game launcher menu\n"
        "• /spy — Spyfall (3–10 players + location reference)\n"
        "• /ttt [bet or bot] — Tic-Tac-Toe (reply to challenge, open lobby, or vs AI)\n"
        "• /rps [bet or bot] — Rock-Paper-Scissors (Best of 3 or 5)\n"
        "• /quiz [category] — Trivia Race (5, 8, or 10 rounds)\n"
        "• /word — Group Word Guess (tap letters or reply with full word)\n"
        "• /dice [bet] — 2d6 Dice Battle pot (default 50 coins)\n"
        "• /bj [bet] — Blackjack 21 vs Dealer (solo or group table)\n"
        "• /mine [bet] — 4×4 Minefield (collect gems, dodge hidden bombs)\n"
        "• /code — 4-digit Codebreaker (Bulls & Cows via reply)\n"
        "• /activegames — View and manage open games in this group\n"
        "• /cancelgame [name] — Cancel an open game (creator or admin)"
    ),
    "help_fun": (
        "📖 <b>Hooshang Guide — Part 2: Fun & Party</b>\n\n"
        "• /fun — Entertainment hub\n"
        "• /tod — Truth or Dare + Spin-the-Bottle circle\n"
        "• /wyr — Live Would You Rather poll\n"
        "• /fal (or /hafez) — Hafez poem & fortune\n"
        "• /luck — Your daily luck meter\n"
        "• /riddle — Group riddle (+30 coins for the first reply solver)\n"
        "• /ship — Compatibility check (reply to someone or pass two names)\n"
        "• /award — Bestow a playful daily group title (reply to a member)\n"
        "• /roast — Friendly lighthearted roast (reply or name)\n"
        "• /compliment — Wholesome compliment (reply or name)\n"
        "• /story [topic] — Start a collaborative group story"
    ),
    "help_economy": (
        "📖 <b>Hooshang Guide — Part 3: Economy & Admin</b>\n\n"
        "• /daily — Claim daily coins (with consecutive-day streak bonuses!)\n"
        "• /profile — Your rank, level, coins, badges, perks & stats\n"
        "• /top (or /leaderboard) — Tabbed leaderboard (XP, Coins, Streak, Wins)\n"
        "• /shop — Spend coins on custom titles, Streak Shield & Luck Charm\n"
        "• /give [amount] — Gift coins to another member (reply to their message)\n"
        "• /settings — Group admin controls (language, toggles, turn timer & score reset)"
    ),
    "group_only": "This command is built for groups! Add me to a group chat and try it there 😊",
    "admin_only": "⛔ Only group admins can change these settings.",
    "games_disabled": "⛔ Group games are currently disabled by an admin.",
    "fun_disabled": "⛔ Entertainment features are currently disabled by an admin.",
    "unknown_game": "❓ That game type is not recognized.",
    "game_already_active": "⚠️ A game of this type is already open here! Finish it or use /cancelgame.",
    "no_active_games": "No active games are running right now 🤷‍♂️ Start one with /games!",
    "game_cancelled_ok": "🗑 Game cancelled and any entry coins were refunded.",
    "game_expired_ok": "⌛ This game timed out and any entry coins were refunded.",
    "not_allowed_cancel": "⛔ Only the game creator or a group admin can cancel this game.",
    "settings_title": "⚙️ <b>Group Settings</b>\nManage Hooshang's language, features, and timers for this chat:",
    "lang_label": "🌐 Language: English (EN)",
    "games_on": "🎮 Group Games: ON ✅",
    "games_off": "🎮 Group Games: OFF ❌",
    "fun_on": "🎭 Fun & Fortune: ON ✅",
    "fun_off": "🎭 Fun & Fortune: OFF ❌",
    "ai_on": "🤖 AI Party Host: ON ✅",
    "ai_off": "🤖 AI Party Host: OFF ❌",
    "timeout_label": "⏱ Turn Timer: {seconds}s",
    "reset_scores_btn": "🗑 Reset Group Scores",
    "reset_confirm_btn": "⚠️ Yes, Reset All Scores",
    "reset_cancel_btn": "↩️ Cancel",
    "scores_reset_done": "🧹 All coins, XP, badges, and records in this group have been reset!",
    "daily_claimed": (
        "🎁 <b>Daily reward claimed!</b>\n"
        "➕ <b>{coins} coins</b> 🪙 added to your wallet{streak_note}\n"
        "🔥 Daily streak: <b>{daily_streak} day(s)</b>\n"
        "💰 New balance: <b>{balance} coins</b>"
    ),
    "daily_already": "⏳ You already claimed today's bonus! Come back in {hours}h {minutes}m.",
    "profile_card": (
        "👤 <b>{name}'s Profile</b>{title_line}\n"
        "🎖 Rank: <b>{rank}</b> — Level <b>{level}</b>\n"
        "✨ XP: {xp_bar} ({xp_cur}/{xp_req} | Total: <b>{xp} XP</b>)\n"
        "🪙 Coins: <b>{coins}</b> | 💎 Total Won: <b>{total_won}</b>\n"
        "🎮 Played: <b>{played}</b> | 🏆 Won: <b>{won}</b> ({win_rate}%)\n"
        "🔥 Win Streak: <b>{streak}</b> | ⭐ Best Streak: <b>{best_streak}</b>\n"
        "🧩 Riddles Solved: <b>{riddles}</b> | 📅 Daily Streak: <b>{daily_streak}</b>d\n"
        "🎒 Perks: {perks}\n"
        "🏅 Badges: {badges}"
    ),
    "leaderboard_empty": "🏆 No scores recorded in this group yet! Start with /games or /daily.",
    "leaderboard_title_xp": "🏆 <b>Group Leaderboard (by XP)</b>\n\n",
    "leaderboard_title_coins": "🪙 <b>Richest Players (by Coins)</b>\n\n",
    "leaderboard_title_streak": "🔥 <b>Top Win Streaks</b>\n\n",
    "leaderboard_title_wins": "🎯 <b>Most Victories</b>\n\n",
    "shop_title": (
        "🛍 <b>Hooshang Coin Shop</b>\n"
        "💰 Your balance: <b>{coins} coins</b> 🪙\n"
        "Unlock custom profile titles and handy gameplay perks:\n\n"
        "{catalog}"
    ),
    "give_usage": "💸 To gift coins, reply to someone's message with: <code>/give 50</code>",
    "give_no_bots": "🤖 You can't send coins to a bot!",
    "give_self": "😅 You can't transfer coins to yourself!",
    "give_invalid_amount": "⚠️ Transfer amount must be a number between {min_amt} and {max_amt} coins.",
    "give_insufficient": "🪙 Not enough coins! Your balance: <b>{balance} coins</b>",
    "give_success": (
        "💸 <b>Coin Transfer Complete!</b>\n"
        "{sender} sent <b>{amount} coins 🪙</b> to {receiver}!\n"
        "💰 Sender balance: {sender_bal} | Receiver: {receiver_bal}"
    ),
    "active_games_title": "🕹 <b>Active Games in This Group:</b>\nUse the buttons below to manage or cancel an open session:",
    "error_generic": "😅 Something went wrong. Please try again in a moment!",
}
