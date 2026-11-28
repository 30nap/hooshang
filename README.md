# Hooshang (هوشنگ) — Group Game & Entertainment Telegram Bot

A lightweight, **PythonAnywhere Free Tier-ready** Telegram bot for **multiplayer group games** and **group entertainment**, built with **Flask (WSGI webhook)**, **pyTelegramBotAPI (sync)**, and **SQLite + SQLAlchemy 2.0**.

## Features

### Multiplayer Group Games (`/games`)
- **🕵️ Spyfall (`/spy`):** 3–10 player deduction game with private role popups (`show_alert=True` — no DM `/start` required), voting, and Spy location guessing.
- **❌⭕ Tic-Tac-Toe (`/ttt`):** 2-player interactive `3×3` inline grid with optional reply-to-user challenges and turn-timeout claims.
- **🪨📄✂️ Rock-Paper-Scissors Duel (`/rps`):** Best-of-3 duel with hidden picks until both players lock in.
- **🧠 Multiplayer Trivia Race (`/quiz`):** 5-round group quiz with speed scoring and live group scoreboard.
- **🔤 Group Word Guess (`/word`):** Cooperative Hangman-style word puzzle with an inline letter bank + direct reply-to-bot word guesses (works in Persian & English).
- **🎲 Dice Battle (`/dice [bet]`):** Virtual-coin `2d6` pot battle with automatic refunds on cancellation.

### Group Entertainment & Economy (`/fun`)
- **🎭 Truth or Dare (`/tod`):** Interactive Spin-the-Bottle circle + curated Truth/Dare prompts.
- **⚖️ Would You Rather (`/wyr`):** Live voting with animated percentage bars.
- **🔮 Hafez Fortune (`/fal`):** Authentic Hafez poetry with interpretations.
- **🍀 Daily Luck (`/luck`):** Consistent daily luck meter per group member.
- **🧩 Group Riddles (`/riddle`):** Interactive riddles with hints and +30 coin prizes for first reply solver.
- **💘 Ship (`/ship`) & 🎖 Awards (`/award`):** Playful compatibility meter and daily group titles.
- **🪙 Per-Group Economy & Admin Controls:** Virtual coins, XP/levels, win streaks, `/daily`, `/profile`, `/top`, and `/settings` (language `🇮🇷 فارسی / 🇬🇧 English`, feature toggles, score reset).
- **🤖 Optional AI Party Host (`/roast`, `/story`):** Uses Gemini REST API when `GEMINI_API_KEY` is set, and falls back to built-in offline templates otherwise.

---

## Deploying on PythonAnywhere Free Tier (Step-by-Step)

PythonAnywhere Free accounts do not allow background daemons (`Always-on tasks`) and restrict outbound requests to an allowlist (`api.telegram.org` is allowed). Because this bot uses a **synchronous Flask WSGI webhook** and **SQLite**, it runs cleanly on a free account with zero external database setup.

### 1. Prepare Your Bot in `@BotFather`
1. Create a bot via `@BotFather` and copy `TELEGRAM_BOT_TOKEN`.
2. Send `/setprivacy` to `@BotFather`, select your bot, and choose **`Disable`** (optional, only needed if you want extra group chat interactions; all inline games and reply-based guesses work even with Privacy enabled).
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
