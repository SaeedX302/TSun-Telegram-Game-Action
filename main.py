"""Show a "playing a game" status when someone sends a private message.

Credentials come from the environment (or a local .env file), never from
this file, so real values can't be committed by accident:

    TG_API_ID    numeric API ID from https://my.telegram.org
    TG_API_HASH  API hash from https://my.telegram.org
    TG_PHONE     phone number in international format, e.g. +923001234567
"""

import asyncio
import os
import re

from telethon import TelegramClient, events

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv is optional; real env vars still work
    load_dotenv = None

# How long the "playing a game" status stays up per incoming message.
ACTION_SECONDS = 8

# Chats that already have the status showing. Without this guard, a second
# message in the same chat starts a second action context, and whichever
# one finishes first sends a cancel that kills the other's status early.
_active_chats = set()


def load_config(env=None):
    """Read and validate credentials, failing with a clear message.

    The old script passed placeholder strings straight to TelegramClient,
    which crashed with a confusing error (api_id must be an int).
    """
    env = os.environ if env is None else env
    api_id = (env.get("TG_API_ID") or "").strip()
    api_hash = (env.get("TG_API_HASH") or "").strip()
    phone = (env.get("TG_PHONE") or "").strip()

    problems = []
    if not api_id.isdigit() or int(api_id) <= 0:
        problems.append("TG_API_ID must be your numeric API ID")
    if not re.fullmatch(r"[0-9a-fA-F]{32}", api_hash):
        problems.append("TG_API_HASH must be your 32-character API hash")
    if not re.fullmatch(r"\+\d{7,15}", phone):
        problems.append("TG_PHONE must be like +923001234567 (country code, no spaces)")

    if problems:
        raise SystemExit(
            "Missing or invalid configuration:\n- "
            + "\n- ".join(problems)
            + "\nSet them in your environment or in a .env file "
            "(see .env.example). Get API credentials from https://my.telegram.org"
        )

    return int(api_id), api_hash, phone


async def show_game_action(client, chat_id, duration=ACTION_SECONDS):
    """Show the game status in one chat, at most once at a time per chat."""
    if chat_id in _active_chats:
        return
    _active_chats.add(chat_id)
    try:
        async with client.action(chat_id, "game"):
            await asyncio.sleep(duration)
    except Exception as exc:  # log locally; never reply errors to the sender
        print(f"Could not show game status in chat {chat_id}: {exc}")
    finally:
        _active_chats.discard(chat_id)


def register_handlers(client):
    # incoming=True replaces the old get_me() call on every message (an
    # extra API request each time) just to ignore our own outgoing texts.
    @client.on(events.NewMessage(incoming=True))
    async def handle_action(event):
        if event.is_private:
            await show_game_action(client, event.chat_id)

    return handle_action


async def main():
    if load_dotenv is not None:
        load_dotenv()
    api_id, api_hash, phone = load_config()

    # Session name kept from the original script so an existing login
    # (aayco.session) keeps working instead of asking for a new code.
    client = TelegramClient("aayco", api_id, api_hash)
    register_handlers(client)

    await client.start(phone=phone)
    print("Running... press Ctrl+C to stop")
    await client.run_until_disconnected()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Stopped")
