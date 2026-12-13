"""Прогон настоящего диспетчера с поддельными Telegram и helper."""
import asyncio
import base64
import time
from datetime import datetime

import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from bot.core.config import Config
from bot.core.db import DB
from bot.main import build_dispatcher

OWNER, ADMIN, STRANGER = 100, 200, 300


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls = []

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if type(method).__name__.startswith("Send"):
            return Message(message_id=len(self.calls), date=datetime.now(),
                           chat=Chat(id=method.chat_id, type="private")).as_(bot)
        return True

    async def close(self):
        pass

    async def stream_content(self, *a, **k):
        yield b""


class FakeHelper:
    def __init__(self):
        self.calls = []

    async def query(self, *args):
        self.calls.append(args)
        if args[0] == "list":
            return [{"name": "phone", "ip": "10.9.9.2", "expires_at": None}]
        if args[0] == "stats":
            return [{"name": "phone", "rx": 2048, "tx": 0, "last_handshake": int(time.time())}]
        if args[0] == "files":
            b = base64.b64encode(b"vpn://x").decode()
            return {"ok": True, "conf": b, "qr": b, "vpnuri": b}
        status = {"add": "created", "remove": "removed", "regen": "regenerated"}.get(args[0], "")
        return {"ok": True, "results": [{"status": status}]}

    change = query


class Env:
    def __init__(self, tmp_path):
        self.db = DB(str(tmp_path / "t.sqlite"))
        self.helper = FakeHelper()
        self.session = FakeSession()
        self.bot = Bot("1:test", session=self.session,
                       default=DefaultBotProperties(parse_mode="HTML"))
        self.dp = build_dispatcher(Config("1:test", OWNER, "", 300), self.db, self.helper)
        self.n = 0

    def _msg(self, uid, text, chat_type="private"):
        self.n += 1
        return Message(message_id=self.n, date=datetime.now(), text=text,
                       chat=Chat(id=uid, type=chat_type),
                       from_user=User(id=uid, is_bot=False, first_name="u"))

    def send(self, uid, text, chat_type="private"):
        return self._feed(message=self._msg(uid, text, chat_type))

    def press(self, uid, data):
        return self._feed(callback_query=CallbackQuery(
            id=str(self.n), chat_instance="x", data=data, message=self._msg(uid, "m"),
            from_user=User(id=uid, is_bot=False, first_name="u")))

    def _feed(self, **kw):
        self.session.calls.clear()
        asyncio.run(self.dp.feed_update(self.bot, Update(update_id=self.n, **kw)))
        return self.session.calls

    def texts(self):
        return " ".join(str(getattr(c, "text", "") or "") for c in self.session.calls)


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


def test_stranger_can_do_nothing(env):
    env.send(STRANGER, "/start")
    assert str(STRANGER) in env.texts()
    for text in ("/menu", "/admin_add 300", "phone"):
        assert env.send(STRANGER, text) == []
    for data in ("cl:0", "add", "rm!:1", "cfg:1", "rs!", "adm"):
        assert env.press(STRANGER, data) == []
    assert env.helper.calls == [] and env.db.admins() == []


def test_group_ignored(env):
    assert env.send(OWNER, "/start", chat_type="group") == []


def test_admin_cannot_manage_admins(env):
    env.db.add_admin(ADMIN)
    env.send(ADMIN, "/admin_add 999")
    env.press(ADMIN, "adm")
    assert env.db.admins() == [ADMIN]


def test_owner_adds_and_removes_admin(env):
    env.send(OWNER, f"/admin_add {ADMIN}")
    assert env.db.admins() == [ADMIN]
    env.send(OWNER, f"/admin_del {ADMIN}")
    assert env.press(ADMIN, "cl:0") == []


def test_list_and_card(env):
    env.press(OWNER, "cl:0")
    assert "онлайн: 1" in env.texts()
    env.press(OWNER, f"c:{env.db.ref('phone')}")
    assert "10.9.9.2" in env.texts() and "Отключить" not in env.texts()
    env.press(OWNER, f"off:{env.db.ref('phone')}")
    assert ("block", "phone") in env.helper.calls


def test_add_flow_sends_config_and_schedules_deletion(env):
    env.press(OWNER, "add")
    env.send(OWNER, "bad name")
    assert "Не подходит" in env.texts()
    env.send(OWNER, "laptop")
    env.press(OWNER, "term:7d")
    assert ("add", "laptop", "7d") in env.helper.calls
    assert len(env.db.due(int(time.time()) + 301)) == 4
    assert env.db.due(int(time.time())) == []


def test_term_without_dialog_does_nothing(env):
    env.press(OWNER, "term:7d")
    assert env.helper.calls == []


def test_delete_needs_confirmation(env):
    ref = env.db.ref("phone")
    env.press(OWNER, f"rm?:{ref}")
    assert env.helper.calls == []
    env.press(OWNER, f"rm!:{ref}")
    assert env.helper.calls == [("remove", "phone")]
    log = env.db.conn.execute("SELECT user_id, action, target, result FROM audit").fetchall()
    assert log == [(OWNER, "remove", "phone", "ok")]
