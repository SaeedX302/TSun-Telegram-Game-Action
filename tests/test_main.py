import asyncio
import sys
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

telethon = types.ModuleType("telethon")


class FakeEvents:
    class NewMessage:
        def __init__(self, incoming=False):
            self.incoming = incoming


class FakeErrors:
    class RPCError(Exception):
        pass


telethon.TelegramClient = object
telethon.errors = FakeErrors
telethon.events = FakeEvents
sys.modules.setdefault("telethon", telethon)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main


class FakeAction:
    def __init__(self, client):
        self.client = client
        self.number = client.entries + 1

    async def __aenter__(self):
        self.client.entries += 1
        self.client.order.append(f"enter{self.number}")
        if self.client.fail_action:
            raise RuntimeError("boom")
        return self

    async def __aexit__(self, *args):
        self.client.order.append(f"exit-start{self.number}")
        if self.number == 1 and self.client.block_first_exit:
            self.client.exiting.set()
            await self.client.release_exit.wait()
        self.client.order.append(f"exit-done{self.number}")
        self.client.exited_at = time.monotonic()
        return False


class FakeClient:
    def __init__(
        self,
        authorized=True,
        block_first_exit=False,
        fail_action=False,
        fail_send=False,
        fail_direct_lookup=False,
    ):
        self.authorized = authorized
        self.block_first_exit = block_first_exit
        self.fail_action = fail_action
        self.fail_send = fail_send
        self.fail_direct_lookup = fail_direct_lookup
        self.direct_lookups = 0
        self.sent = []
        self.entries = 0
        self.order = []
        self.exited_at = None
        self.exiting = asyncio.Event()
        self.release_exit = asyncio.Event()
        self.handler = None
        self.incoming = None
        self.started_with = None
        self.action_entities = []

    def action(self, entity, kind):
        if kind != "game":
            raise AssertionError(kind)
        self.action_entities.append(entity)
        return FakeAction(self)

    def on(self, event):
        self.incoming = event.incoming

        def decorator(func):
            self.handler = func
            return func

        return decorator

    async def get_input_entity(self, chat_id):
        self.direct_lookups += 1
        if self.fail_direct_lookup:
            raise ValueError("Could not find the input entity")
        return ("direct", chat_id)

    async def connect(self):
        pass

    async def is_user_authorized(self):
        return self.authorized

    async def start(self, phone=None):
        self.started_with = phone

    async def send_message(self, target, text):
        if self.fail_send:
            raise RuntimeError("send failed")
        self.sent.append((target, text))


class FakeEvent:
    def __init__(self, is_private, chat_id, sender_id):
        self.is_private = is_private
        self.chat_id = chat_id
        self.sender_id = sender_id
        self.input_chat = None

    async def get_input_chat(self):
        return ("input", self.chat_id)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.good = {
            "TG_API_ID": "12345678",
            "TG_API_HASH": "a" * 32,
            "TG_PHONE": "+923001234567",
        }

    def test_valid_config(self):
        self.assertEqual(main.load_config(self.good)[0], 12345678)

    def test_placeholders_rejected(self):
        bad = {
            "TG_API_ID": "YOUR_API_ID",
            "TG_API_HASH": "YOUR_API_HASH",
            "TG_PHONE": "YOUR_PHONE_NUMBER",
        }
        with self.assertRaises(SystemExit):
            main.load_config(bad)

    def test_non_ascii_and_oversized_api_id_rejected(self):
        for value in ("²", "2147483648", "0"):
            with self.subTest(value=value):
                with self.assertRaises(SystemExit):
                    main.load_config({**self.good, "TG_API_ID": value})


class ActionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        main._deadlines.clear()
        main._entity_cache.clear()
        main._resolution_failures.clear()
        main._last_error_notice = 0.0

    async def test_error_goes_to_saved_messages_once_a_minute(self):
        main._last_error_notice = 0.0
        client = FakeClient(fail_action=True)
        await main.show_game_action(client, 7, duration=0.01)
        await main.show_game_action(client, 7, duration=0.01)
        self.assertEqual(len(client.sent), 1)
        self.assertEqual(client.sent[0][0], "me")
        self.assertIn("boom", client.sent[0][1])
        self.assertEqual(main._deadlines, {})

    async def test_saved_message_failure_does_not_raise(self):
        main._last_error_notice = 0.0
        client = FakeClient(fail_action=True, fail_send=True)
        await main.show_game_action(client, 7, duration=0.01)
        self.assertEqual(client.sent, [])
        self.assertEqual(main._deadlines, {})

    async def test_later_message_extends_deadline_without_new_action(self):
        client = FakeClient()
        start = time.monotonic()
        worker = asyncio.create_task(main.show_game_action(client, 42, duration=0.2))
        await asyncio.sleep(0.15)
        await main.show_game_action(client, 42, duration=0.2)
        await worker
        self.assertEqual(client.entries, 1)
        self.assertGreaterEqual(client.exited_at - start, 0.33)
        self.assertEqual(main._deadlines, {})

    async def test_extension_during_cleanup_starts_fresh_action(self):
        client = FakeClient(block_first_exit=True)
        worker = asyncio.create_task(main.show_game_action(client, 7, duration=0.05))
        await client.exiting.wait()
        extended_at = time.monotonic()
        await main.show_game_action(client, 7, duration=0.2)
        self.assertEqual(client.entries, 1)
        client.release_exit.set()
        await worker
        self.assertEqual(client.entries, 2)
        self.assertEqual(
            client.order,
            ["enter1", "exit-start1", "exit-done1", "enter2", "exit-start2", "exit-done2"],
        )
        self.assertGreaterEqual(client.exited_at - extended_at, 0.19)
        self.assertEqual(main._deadlines, {})

    async def test_handler_waits_for_own_id_and_filters_saved_messages(self):
        client = FakeClient()
        set_own_id = main.register_handlers(client)
        calls = []

        async def fake_show(cl, chat_id, entity=None):
            calls.append((chat_id, entity))

        with patch.object(main, "show_game_action", fake_show):
            early = asyncio.create_task(client.handler(FakeEvent(True, 2, 2)))
            saved_early = asyncio.create_task(client.handler(FakeEvent(True, 99, 99)))
            await asyncio.sleep(0.05)
            self.assertEqual(calls, [])
            set_own_id(99)
            await asyncio.gather(early, saved_early)
            await client.handler(FakeEvent(False, 1, 1))
            await client.handler(FakeEvent(True, 5, 99))
            await client.handler(FakeEvent(True, 3, 3))
        self.assertTrue(client.incoming)
        self.assertEqual(calls, [(2, ("input", 2)), (3, ("input", 3))])

    async def test_handler_direct_lookup_when_dialog_scan_misses(self):
        client = FakeClient()
        set_own_id = main.register_handlers(client)
        set_own_id(99)
        calls = []

        async def fake_show(cl, chat_id, entity=None):
            calls.append((chat_id, entity))

        event = FakeEvent(True, 8305241389, 8305241389)

        async def no_input_chat():
            return None

        event.get_input_chat = no_input_chat
        with patch.object(main, "show_game_action", fake_show):
            await client.handler(event)
            await client.handler(event)
        self.assertEqual(
            calls,
            [
                (8305241389, ("direct", 8305241389)),
                (8305241389, ("direct", 8305241389)),
            ],
        )
        self.assertEqual(client.direct_lookups, 1)

    async def test_resolution_failure_logged_and_not_retried_immediately(self):
        client = FakeClient(fail_direct_lookup=True)
        set_own_id = main.register_handlers(client)
        set_own_id(99)
        calls = []

        async def fake_show(cl, chat_id, entity=None):
            calls.append((chat_id, entity))

        event = FakeEvent(True, 8549322085, 8549322085)

        async def no_input_chat():
            return None

        event.get_input_chat = no_input_chat
        with patch.object(main, "show_game_action", fake_show):
            with patch("builtins.print") as printed:
                await client.handler(event)
                await client.handler(event)
        self.assertEqual(calls, [(8549322085, None), (8549322085, None)])
        self.assertEqual(client.direct_lookups, 1)
        printed.assert_called_once()
        self.assertIn("8549322085", printed.call_args[0][0])

    async def test_action_uses_input_entity_not_bare_chat_id(self):
        client = FakeClient()
        entity = ("input", 8862641954)
        await main.show_game_action(client, 8862641954, entity=entity, duration=0.01)
        self.assertEqual(client.action_entities, [entity])


class StartupTests(unittest.IsolatedAsyncioTestCase):
    async def test_authorized_session_never_prompts(self):
        client = FakeClient(authorized=True)
        with patch.object(sys, "stdin") as stdin:
            stdin.isatty.return_value = False
            await main.ensure_authorized(client, "+923001234567")
        self.assertIsNone(client.started_with)

    async def test_no_session_non_interactive_fails_clearly(self):
        client = FakeClient(authorized=False)
        with patch.object(sys, "stdin") as stdin:
            stdin.isatty.return_value = False
            with self.assertRaises(SystemExit):
                await main.ensure_authorized(client, "+923001234567")
        self.assertIsNone(client.started_with)

    async def test_no_session_interactive_logs_in(self):
        client = FakeClient(authorized=False)
        with patch.object(sys, "stdin") as stdin:
            stdin.isatty.return_value = True
            await main.ensure_authorized(client, "+923001234567")
        self.assertEqual(client.started_with, "+923001234567")


if __name__ == "__main__":
    unittest.main()
