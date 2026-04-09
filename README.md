<div align="center">

# 🎮 TSun Telegram Game Action

**Your Telegram account, quietly “playing a game” whenever a DM lands.**

<img src="assets/preview.png" alt="Telegram showing a playing a game status" width="445">




<sub>What the other person sees when they message you. Name blurred for privacy.</sub>

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Telethon](https://img.shields.io/badge/Telethon-user%20client-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)
![Status](https://img.shields.io/badge/status-playing%20a%20game-8A2BE2?style=for-the-badge)

</div>

---

## ✨ What it does

When someone sends you a **private message**, your account shows the
**“playing a game”** status in that chat for **8 seconds**. No reply is sent,
nothing is stored, and your messages are never touched.

| Situation | Result |
| --- | --- |
| Someone sends you a private message | 🎮 “playing a game” for 8 seconds |
| More messages keep arriving | The timer refreshes — 8 seconds after the **last** message |
| Group or channel message | Nothing happens |
| Saved Messages / your own messages | Ignored |
| Something goes wrong | The error is sent to your own Saved Messages only — never to the other person |

## 🚀 Quick start

### 1. Clone and install

```bash
git clone https://github.com/SaeedX302/TSun-Telegram-Game-Action.git
cd TSun-Telegram-Game-Action
pip install -r requirements.txt
```

### 2. Add your credentials

```bash
cp .env.example .env
```

Then edit `.env` and replace the placeholders with your own values:

```env
TG_API_ID=YOUR_API_ID
TG_API_HASH=YOUR_API_HASH
TG_PHONE=YOUR_PHONE_NUMBER
```

Get your API ID and hash from
[my.telegram.org](https://my.telegram.org) → **API development tools**.
Use your phone number in international format, country code included,
with no spaces.

### 3. Run it

```bash
python main.py
```

The first run asks for the login code Telegram sends you (and your 2FA
password, if you have one), so run it once in a real terminal. Your login is
saved in a local session file, and later runs start without asking again.
If there is no saved session and no terminal to log in from, the script
exits immediately with a clear message instead of hanging.

Stop it any time with `Ctrl+C`.

## ⚙️ Configuration

| Variable | What it is |
| --- | --- |
| `TG_API_ID` | Your numeric Telegram API ID |
| `TG_API_HASH` | Your 32-character Telegram API hash |
| `TG_PHONE` | Your phone number with country code, e.g. starting with `+` |

Values can come from a `.env` file or from real environment variables.
Invalid or placeholder values are rejected at startup with a message telling
you exactly what to fix.

## 🧠 How it works

This is a [Telethon](https://docs.telethon.dev) **user client**, not a Bot API
bot — it runs on your own account, which is why it needs an API ID/hash
instead of a bot token.

- The handler is registered before connecting, so messages that arrive
  during login are not missed; they wait until your own account ID is known,
  then Saved Messages and your own messages are filtered out.
- Each chat gets its own deadline. A new message pushes that chat's deadline
  to 8 seconds from now, so overlapping messages never cancel each other's
  status early — and an extension that arrives while Telethon is closing
  the action still gets its full window.
- When the deadline passes, the action is cancelled cleanly and the status
  clears on time.

## 🧪 Tests

```bash
python -m unittest discover -s tests -v
```

The test suite uses a stubbed Telethon client, so it runs anywhere without
a Telegram account or network access.

## 🔐 Privacy & safety

- **Never share your `.env` file or session file.** The session file is a
  logged-in copy of your account — anyone who has it, has your account.
  Both are already covered by `.gitignore`.
- Only run this on **your own account**, and use it responsibly. Automating
  a user account is your responsibility under Telegram's terms.
- The script does not reply to anyone or store message content. Errors are
  printed in your terminal and sent to your own Saved Messages (at most once
  a minute, so a failure loop cannot spam you).

## ❓ FAQ

**Why doesn't it reply?**
By design. It only shows the status — what you say back is up to you.

**Why was the status up for longer than 8 seconds?**
Because messages kept arriving. It always ends 8 seconds after the last one.

**Does it work in groups?**
No, private chats only.

**Can I use a bot token instead?**
No. The “playing a game” action is a user-account status, so it needs a user
client with your API ID and hash.

## 📁 Project structure

```text
.
├── main.py            # the whole script
├── requirements.txt   # telethon + python-dotenv
├── .env.example       # copy to .env and fill in your values
├── assets/
│   └── preview.png    # example status preview
└── tests/
    └── test_main.py   # regression tests (stubbed Telethon)
```

---

<div align="center">

ReMade by **TSun Studio**<br>
<sub>Credits to <a href="https://t.me/ded_d">@ded_d</a></sub>

<sub>Unofficial project. Not affiliated with, endorsed by, or connected to Telegram.</sub>

</div>
