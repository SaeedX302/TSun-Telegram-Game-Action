import asyncio
import os
import re
import sys
import time

from telethon import TelegramClient, errors, events

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

ACTION_SECONDS = 8
ERROR_NOTICE_SECONDS = 60
RESOLUTION_FAILURE_TTL = 300
_deadlines = {}
_entity_cache = {}
_resolution_failures = {}
_last_error_notice = 0.0


def load_config(env=None):
    env = os.environ if env is None else env
    api_id_text = (env.get("TG_API_ID") or "").strip()
    api_hash = (env.get("TG_API_HASH") or "").strip()
    phone = (env.get("TG_PHONE") or "").strip()

    problems = []
    api_id = None
    if re.fullmatch(r"[0-9]+", api_id_text):
        parsed = int(api_id_text)
        if 0 < parsed <= 2147483647:
            api_id = parsed
    if api_id is None:
        problems.append("TG_API_ID must be your numeric API ID")
    if not re.fullmatch(r"[0-9a-fA-F]{32}", api_hash):
        problems.append("TG_API_HASH must be your 32-character API hash")
    if not re.fullmatch(r"\+\d{7,15}", phone):
        problems.append("TG_PHONE must be your number with country code and no spaces")

    if problems:
        raise SystemExit(
            "Missing or invalid configuration:\n- "
            + "\n- ".join(problems)
            + "\nSet them in your environment or in a .env file. "
            "Get API credentials from https://my.telegram.org"
        )

    return api_id, api_hash, phone


async def report_error(client, chat_id, exc):
    global _last_error_notice
    print(f"Could not show game status in chat {chat_id}: {exc}")
    now = time.monotonic()
    if now - _last_error_notice < ERROR_NOTICE_SECONDS:
        return
    _last_error_notice = now
    try:
        await client.send_message(
            "me",
            "⚠️ TSun Telegram Game Action\n"
            f"Could not show game status in chat {chat_id}:\n{exc}",
        )
    except Exception as send_exc:
        print(f"Could not send error to Saved Messages: {send_exc}")


async def show_game_action(client, chat_id, entity=None, duration=ACTION_SECONDS):
    if chat_id in _deadlines:
        _deadlines[chat_id] = max(_deadlines[chat_id], time.monotonic() + duration)
        return

    _deadlines[chat_id] = time.monotonic() + duration
    try:
        while True:
            async with client.action(entity if entity is not None else chat_id, "game"):
                while True:
                    remaining = _deadlines[chat_id] - time.monotonic()
                    if remaining <= 0:
                        break
                    await asyncio.sleep(remaining)
            if _deadlines[chat_id] <= time.monotonic():
                break
    except Exception as exc:
        _deadlines.pop(chat_id, None)
        await report_error(client, chat_id, exc)
    finally:
        _deadlines.pop(chat_id, None)


def register_handlers(client):
    own_id = None
    ready = asyncio.Event()

    @client.on(events.NewMessage(incoming=True))
    async def handle_action(event):
        if not event.is_private:
            return
        await ready.wait()
        if event.chat_id == own_id or event.sender_id == own_id:
            return
        entity = event.input_chat or _entity_cache.get(event.chat_id)
        failed_until = _resolution_failures.get(event.chat_id, 0.0)
        if (
            entity is None
            and event.chat_id not in _deadlines
            and time.monotonic() >= failed_until
        ):
            try:
                entity = await event.get_input_chat()
                if entity is None:
                    entity = await client.get_input_entity(event.chat_id)
            except (ValueError, errors.RPCError) as exc:
                print(
                    f"Could not resolve input entity for chat {event.chat_id}: {exc}"
                )
                entity = None
            if entity is None:
                _resolution_failures[event.chat_id] = (
                    time.monotonic() + RESOLUTION_FAILURE_TTL
                )
            else:
                _entity_cache[event.chat_id] = entity
                _resolution_failures.pop(event.chat_id, None)
        await show_game_action(client, event.chat_id, entity=entity)

    def set_own_id(value):
        nonlocal own_id
        own_id = value
        ready.set()

    return set_own_id


async def ensure_authorized(client, phone):
    await client.connect()
    if await client.is_user_authorized():
        return
    if not sys.stdin.isatty():
        raise SystemExit(
            "No saved Telegram session. Run this once in a terminal to log in, "
            "then it can run without interaction."
        )
    await client.start(phone=phone)


async def main():
    if load_dotenv is not None:
        load_dotenv()
    api_id, api_hash, phone = load_config()

    client = TelegramClient("aayco", api_id, api_hash)
    set_own_id = register_handlers(client)
    await ensure_authorized(client, phone)
    me = await client.get_me()
    set_own_id(me.id)

    print("Running... press Ctrl+C to stop")
    await client.run_until_disconnected()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Stopped")
