# Hooshang (هوشنگ) — Group Game & Entertainment Telegram Bot

A feature-rich, **PythonAnywhere Free Tier-ready** Telegram bot for **multiplayer & solo games**, **party entertainment**, and **per-group virtual economy**, built with **Flask (WSGI webhook)**, **pyTelegramBotAPI (sync)**, and **SQLite + SQLAlchemy 2.0**.

## Features

### Multiplayer & Solo Games (`/games`)
- **🕵️ Spyfall (`/spy`):** 3–10 player deduction game with private role popups (`show_alert=True` — no DM `/start` required), location reference popup, dynamic language support, voting, and Spy location guessing.
- **❌⭕ Tic-Tac-Toe (`/ttt [bet|bot]`):** Interactive `3×3` grid supporting reply-to-user challenges, optional coin wagers, smart Hooshang AI mode, winning-line highlights, turn-timeout claims, and instant Rematch.
- **🪨📄✂️ Rock-Paper-Scissors Duel (`/rps [bet|bot]`):** Best-of-3 or Best-of-5 hidden-pick duel with optional wagers, AI opponent mode, and Rematch.
- **🧠 Trivia Race (`/quiz [category]`):** Category-selectable & 5/8/10-round group or solo quiz with speed scoring, answer streaks, and live scoreboard.
- **🔤 Group Word Guess (`/word`):** Cooperative/competitive Hangman-style word puzzle with inline letter bank, full-word reply guesses, life tracking, and contributor rewards.
- **🎲 Dice Battle (`/dice [bet]`):** Virtual-coin `2d6` pot battle with doubles tie-breakers and automatic refunds on cancellation.
- **🃏 Blackjack 21 (`/bj [bet]`):** 1–5 player Blackjack table vs Hooshang Dealer with Hit, Stand, and Double Down.
- **💣 Minefield Treasure (`/mine [bet]`):** `4×4` hidden-bomb & gem grid supporting solo push-your-luck Cash Out or multiplayer survival.
- **🔢 4-Digit Codebreaker (`/code`):** Bulls & Cows deduction game played via message replies with optional digit hints.
- **🕹 Game Management (`/activegames`, `/cancelgame`):** Inspect or cancel open game sessions cleanly with automatic coin refunds and expiration cleanup.

### Group Entertainment & Economy (`/fun`)
- **🎭 Truth or Dare (`/tod`):** Interactive Spin-the-Bottle circle (Join, Leave, Spin to select a player, Truth/Dare, Close).
- **⚖️ Would You Rather (`/wyr`):** Live voting with progress bars, next-dilemma refresh, and poll closing.
- **🔮 Hafez Fortune (`/fal`):** 24 curated Hafez verses with bilingual interpretations and moods.
- **🍀 Daily Luck (`/luck`):** Consistent daily luck meter per group member with Luck Charm reroll support.
- **🧩 Group Riddles (`/riddle`):** 28 bilingual riddles with wrong-attempt tracking, hints, and +30 coin / +15 XP prizes.
- **💘 Ship (`/ship`) & 🎖 Awards (`/award`):** Playful daily compatibility meter and random group titles.
- **🤖 Optional AI Party Host (`/roast`, `/compliment`, `/story`):** Uses Gemini REST API when `GEMINI_API_KEY` is set, with rich built-in offline templates otherwise.
- **🪙 Economy, Shop & Progression:** Daily rewards with consecutive-day streak bonuses (`/daily`), rank titles & badges (`/profile`), tabbed leaderboards (`/top`), virtual coin shop (`/shop`), peer coin transfers (`/give`), and admin settings (`/settings` — language `🇮🇷 فارسی / 🇬🇧 English`, feature toggles, configurable turn timeout, and score reset).

---

## Deploying on PythonAnywhere Free Tier (Step-by-Step)

PythonAnywhere Free accounts do not allow background daemons (`Always-on tasks`) and restrict outbound requests to an allowlist (`api.telegram.org` is allowed). Because this bot uses a **synchronous Flask WSGI webhook** and **SQLite**, it runs cleanly on a free account with zero external database setup.

### 1. Prepare Your Bot in `@BotFather`
1. Create a bot via `@BotFather` and copy `TELEGRAM_BOT_TOKEN`.
2. Send `/setprivacy` to `@BotFather`, select your bot, and choose **`Disable`** (optional, only needed if you want non-reply group chat interactions; all inline games and reply-based guesses work even with Privacy enabled).
3. Send `/setjoingroups` -> **`Enable`**.

### 2. Upload Code & Install Dependencies on PythonAnywhere
Open a **Bash console** on PythonAnywhere:

```bash
cd ~
git clone <YOUR_REPO_URL> hooshang
cd ~/hooshang

# Create a virtualenv using your PythonAnywhere Python version (3.10 - 3.13)
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure `.env`
```bash
cp .env.example .env
nano .env
```

Set at minimum:
```dotenv
TELEGRAM_BOT_TOKEN=123456:your-bot-token
WEBHOOK_URL=https://yourusername.pythonanywhere.com
WEBHOOK_SECRET=pick-a-long-random-secret-here
DATABASE_URL=sqlite:////home/yourusername/hooshang/data/hooshang.db
DEFAULT_LANGUAGE=fa
```
*(Replace `yourusername` with your PythonAnywhere username!)*

### 4. Configure the Web App (WSGI)
1. Go to the **Web** tab in your PythonAnywhere dashboard and click **Add a new web app**.
2. Choose **Manual configuration** (do *not* pick Flask quickstart) and select the same Python version as your `.venv`.
3. Under **Virtualenv**, enter:
   `/home/yourusername/hooshang/.venv`
4. Open the **WSGI configuration file** link and replace its contents with:

```python
import os
import sys

project_home = "/home/yourusername/hooshang"
if project_home not in sys.path:
    sys.path.insert(0, project_home)

os.chdir(project_home)

from wsgi import application  # noqa: E402, F401
```
5. Click the green **Reload** button on the Web tab.
6. Visit `https://yourusername.pythonanywhere.com/` in your browser — you should see:
   `{"service":"hooshang-group-games","status":"ok"}`.

### 5. Register the Telegram Webhook
Back in your PythonAnywhere Bash console:

```bash
cd ~/hooshang
source .venv/bin/activate
python scripts/setup_pythonanywhere.py
```

If it prints `[OK] set_webhook -> https://yourusername.pythonanywhere.com/webhook/...`, your bot is live! Add it to a Telegram group and send `/games` or `/fun`.

> **Tip for Free Accounts:** Remember to click **"Run until 3 months from today"** in PythonAnywhere's Web tab periodically so your free web app does not expire.

---

## Local Development & Running Tests

For local testing without setting up HTTPS webhooks, run polling mode:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
# Edit TELEGRAM_BOT_TOKEN in .env
python -m app.main
```

Run linter and test suite:

```bash
ruff check app tests scripts wsgi.py
pytest -v
```
