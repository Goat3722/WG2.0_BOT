"""Обновление: сравнение версий, доступ, старая база, состав установщика."""
import asyncio
import sqlite3
import subprocess
from pathlib import Path

from bot.core import db as database
from bot.core import version
from bot.modules import update as module
from tests.test_bot import Env
from tests.test_full import ADMIN, OWNER, web

ROOT = Path(__file__).resolve().parents[1]


def release(monkeypatch, tag):
    async def fetch():
        return {"tag_name": tag, "body": "**Новое** <b>"}
    monkeypatch.setattr(version, "_fetch", fetch)
    monkeypatch.setattr(version, "CURRENT", "1.9.0")
    version.cache.clear()


def test_version_order_and_scripts(monkeypatch):
    release(monkeypatch, "v1.10.0")
    assert asyncio.run(version.latest())["available"]        # 1.10 новее 1.9
    release(monkeypatch, "v1.8.3")
    assert not asyncio.run(version.latest())["available"]    # назад не откатываем
    subprocess.run(["bash", "-n", str(ROOT / "update.sh")], check=True)
    assert (ROOT / "VERSION").read_text().strip().count(".") == 2


def test_update_is_for_owner_only(tmp_path, monkeypatch):
    release(monkeypatch, "v2.0.0")

    async def scenario(client, login, env):
        admin, owner = await login(ADMIN), await login(OWNER)
        assert (await client.get("/api/update", headers=admin)).status == 403
        assert (await client.post("/api/settings/update", json={}, headers=admin)).status == 403
        assert ("update",) not in env.helper.calls
        info = await (await client.get("/api/update?check=1", headers=owner)).json()
        assert info["available"] and info["latest"] == "2.0.0" and info["current"] == "1.9.0"
        assert (await client.post("/api/settings/update", json={}, headers=owner)).status == 200
        assert ("update",) in env.helper.calls
    web(tmp_path, scenario)


def test_bot_button_and_single_announcement(tmp_path, monkeypatch):
    release(monkeypatch, "v2.0.0")
    env = Env(tmp_path)
    env.press(OWNER, "upd")
    assert "2.0.0" in env.texts()
    env.press(OWNER, "upd!")
    assert ("update",) in env.helper.calls

    sent = []

    async def notify(bot, config, db, text):
        sent.append(text)
        return True
    monkeypatch.setattr(module, "notify", notify)
    for _ in range(3):
        asyncio.run(module.announce(None, None, env.db))
    assert len(sent) == 1


def test_database_from_first_release_still_opens(tmp_path, monkeypatch):
    path = str(tmp_path / "old.sqlite")
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE admins (id INTEGER PRIMARY KEY, added_at INTEGER);
        CREATE TABLE audit (ts INTEGER, user_id INTEGER, action TEXT, target TEXT, result TEXT);
        CREATE TABLE refs (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
        CREATE TABLE state (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE usage (name TEXT, day TEXT, rx INTEGER, tx INTEGER, online INTEGER, PRIMARY KEY (name, day));
        CREATE TABLE counters (name TEXT PRIMARY KEY, rx INTEGER, tx INTEGER);
        CREATE TABLE meta (name TEXT PRIMARY KEY, limit_bytes INTEGER DEFAULT 0, blocked TEXT DEFAULT '', last_seen INTEGER DEFAULT 0);
        CREATE TABLE doomed (chat_id INTEGER, message_id INTEGER, delete_at INTEGER);
        INSERT INTO admins VALUES (7, 1);
    """)
    old.commit()
    old.close()
    db = database.DB(path)
    db.sample("phone", 10, 20, True, 0, "2026-12-01", 60)
    db.set_meta("phone", limit_bytes=5)
    assert db.admins() == [7]
    # переезд новой колонки выполняется один раз
    monkeypatch.setattr(database, "MIGRATIONS", ("ALTER TABLE admins ADD COLUMN note TEXT",))
    database.DB(path)
    database.DB(path)
    assert db.conn.execute("PRAGMA user_version").fetchone()[0] == 1
