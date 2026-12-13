"""Мини-приложение, учёт, лимиты, бэкап и установщики."""
import asyncio
import base64
import hashlib
import hmac
import io
import json
import shutil
import subprocess
import tarfile
import time
from pathlib import Path
from urllib.parse import urlencode

import pytest
from aiohttp.test_utils import TestClient, TestServer

from bot.core.config import Config
from bot.core.db import DB
from bot.core.package import installer
from bot.core.service import GB, Invalid, Service, day
from bot.modules import backup
from bot.web import auth
from bot.web.server import build_app
from tests.test_bot import OWNER, Env, FakeHelper
from tests.test_helper import helper

TOKEN, ADMIN = "1:test", 200
ROOT = Path(__file__).resolve().parents[1]


def init_data(uid, token=TOKEN, age=0):
    fields = {"auth_date": str(int(time.time()) - age), "user": json.dumps({"id": uid}), "signature": "x"}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def test_init_data():
    assert auth.user_from_init_data(init_data(5), TOKEN) == 5
    assert auth.user_from_init_data(init_data(5, token="2:other"), TOKEN) is None
    assert auth.user_from_init_data(init_data(5, age=4000), TOKEN) is None
    assert auth.user_from_init_data(init_data(5).replace("%3A+5", "%3A+6"), TOKEN) is None
    assert auth.user_from_init_data("", TOKEN) is None


def test_session():
    session = auth.issue(5, TOKEN)
    assert auth.verify(session, TOKEN) == 5
    assert auth.verify("6" + session[1:], TOKEN) is None
    assert auth.verify(session, TOKEN, now=time.time() + auth.SESSION_TTL + 5) is None
    assert auth.verify("мусор", TOKEN) is None


def test_counters_survive_restart(tmp_path):
    db = DB(str(tmp_path / "d"))
    for rx, on in ((100, True), (250, True), (40, False)):
        db.sample("a", rx, 0, on, 0, day(), 60)
    assert db.totals("0")["a"] == (290, 0, 120)
    db.rename_client("a", "b")
    assert list(db.totals("0")) == ["b"]


def test_limit_blocks_and_releases(tmp_path):
    db, fake = DB(str(tmp_path / "d")), FakeHelper()
    service = Service(fake, db)
    db.set_meta("phone", limit_bytes=GB)
    db.sample("phone", 2 * GB, 0, True, 0, day(), 60)
    assert asyncio.run(service.enforce_limits()) == [("phone", True)]
    assert db.meta("phone")["blocked"] == "limit" and ("block", "phone") in fake.calls
    db.set_meta("phone", limit_bytes=10 * GB)
    assert asyncio.run(service.enforce_limits()) == [("phone", False)]
    with pytest.raises(Invalid):
        asyncio.run(service.set_limit("phone", "nan"))


def web(tmp_path, scenario):
    env = Env(tmp_path)
    env.db.add_admin(ADMIN)

    async def run():
        config = Config(TOKEN, OWNER, "", 300)
        async with TestClient(TestServer(build_app(env.bot, config, env.db, env.helper))) as client:
            async def login(uid):
                res = await client.post("/api/auth", json={"initData": init_data(uid)})
                return {"Authorization": "Bearer " + (await res.json()).get("token", "")}
            await scenario(client, login, env)
    asyncio.run(run())


def test_web_access(tmp_path):
    async def scenario(client, login, env):
        assert (await client.get("/api/clients")).status == 401
        assert (await client.post("/api/auth", json={"initData": init_data(999)})).status == 401
        admin = await login(ADMIN)
        assert (await client.get("/api/clients", headers=admin)).status == 200
        for what in ("admin_add", "backup_password", "backup_now", "installer", "backup_hour"):
            assert (await client.post(f"/api/settings/{what}", json={"id": "7"}, headers=admin)).status == 403
        assert "journal" not in await (await client.get("/api/settings", headers=admin)).json()
        env.db.del_admin(ADMIN)  # отобранный доступ действует сразу
        assert (await client.get("/api/clients", headers=admin)).status == 401
        assert env.db.admins() == []
    web(tmp_path, scenario)


def test_web_manage(tmp_path):
    async def scenario(client, login, env):
        owner = await login(OWNER)
        res = await client.post("/api/clients", json={"name": "new", "term": "7d", "limit_gb": 5}, headers=owner)
        assert res.status == 200 and ("add", "new", "7d") in env.helper.calls
        assert env.db.meta("new")["limit_bytes"] == 5 * GB
        assert (await client.post("/api/clients", json={"name": "bad name"}, headers=owner)).status == 400
        assert (await client.post("/api/clients/phone/block", json={"blocked": True}, headers=owner)).status == 200
        assert (await client.post("/api/clients/nobody/delete", json={}, headers=owner)).status == 400
        detail = await (await client.get("/api/clients/phone", headers=owner)).json()
        assert detail["blocked"] == "manual" and len(detail["history"]) == 30
        env.session.calls.clear()
        assert (await client.post("/api/clients/phone/send", json={}, headers=owner)).status == 200
        assert [c.chat_id for c in env.session.calls] == [OWNER, OWNER]
        index = await client.get("/")
        assert "script-src" in index.headers["Content-Security-Policy"]
        assert (await client.get("/static/../bot/main.py")).status in (403, 404)
    web(tmp_path, scenario)


def test_daily_backup_once_a_day(tmp_path):
    env = Env(tmp_path)

    async def change(*args):
        env.helper.calls.append(args)
        return {"ok": True, "name": "b.sh", "data": base64.b64encode(b"x").decode()}
    env.helper.change = change
    config = Config(TOKEN, OWNER, "", 300)
    for stamp in ("03:00", "05:00", "05:10"):
        now = time.strptime("2027-01-01 " + stamp, "%Y-%m-%d %H:%M")
        asyncio.run(backup.daily(now, env.bot, config, env.db, env.helper))
    assert env.helper.calls == [("backup",)]


def unpack(script: bytes) -> tuple[bytes, bytes]:
    head, body = script.split(b"\n__PAYLOAD__\n")
    return head, base64.decodebytes(body)


def test_friend_installer_has_no_secrets():
    head, payload = unpack(installer())
    assert b"MODE=install" in head
    with tarfile.open(fileobj=io.BytesIO(payload)) as tar:
        names = tar.getnames()
    assert "code/deploy/setup.sh" in names and "code/webapp/index.html" in names
    assert all(n.startswith("code/") for n in names)
    assert not any(n.endswith((".sqlite", ".conf", ".key")) or n.endswith("/env") for n in names)


@pytest.mark.skipif(not shutil.which("gpg"), reason="нет gpg")
def test_backup_is_encrypted_and_opens(tmp_path, monkeypatch):
    (tmp_path / "backups").mkdir()
    archive = tmp_path / "backups" / "awg_backup_2027-01-01_00-00-00.000.tar.gz"
    archive.write_bytes(b"server-private-key")
    env = tmp_path / "env"
    env.write_text("BOT_TOKEN=secret\n")
    for name, value in (("AWG_DIR", str(tmp_path)), ("ENV_FILE", str(env)), ("CODE_DIR", str(ROOT)),
                        ("BOT_DB", str(tmp_path / "none")), ("BLOCKED", str(tmp_path / "none"))):
        monkeypatch.setattr(helper, name, value)
    monkeypatch.setattr(helper, "run_manage", lambda *a: json.dumps({"ok": True, "path": str(archive)}))
    with pytest.raises(helper.Refused):
        helper.backup()
    with pytest.raises(helper.Refused):
        helper.set_password("short")
    helper.set_password("Correct-horse1")
    head, payload = unpack(base64.b64decode(helper.backup()["data"]))
    assert b"MODE=restore" in head and b"server-private-key" not in payload
    plain = subprocess.run(
        ["gpg", "--homedir", str(tmp_path), "--batch", "--quiet", "--pinentry-mode", "loopback",
         "--passphrase", "Correct-horse1", "-d"], input=payload, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(plain)) as tar:
        assert tar.extractfile("data/awg_backup.tar.gz").read() == b"server-private-key"
        assert b"BACKUP_PASSWORD=Correct-horse1" in tar.extractfile("data/env").read()


def test_block_rules(tmp_path, monkeypatch):
    for name, value in (("AWG_DIR", str(tmp_path)), ("BLOCKED", str(tmp_path / "s" / "b.json")),
                        ("LOCK", str(tmp_path / "lock"))):
        monkeypatch.setattr(helper, name, value)
    (tmp_path / "a.conf").write_text("[Interface]\nAddress = 10.9.9.7/32\n[Peer]\n")
    sent = []
    monkeypatch.setattr(helper.subprocess, "run", lambda *a, **k: sent.append(k["input"]))
    assert helper.set_blocked("a", True)["blocked"] == ["a"]
    assert "elements = { 10.9.9.7 }" in sent[-1]
    helper.set_blocked("a", None, rename_to="a2")  # конфига a2 нет: запись выбывает
    assert helper.load_blocked() == []
    with pytest.raises(helper.Refused):
        helper.set_blocked("ghost", True)
    if shutil.which("nft"):
        monkeypatch.undo()
        for ips in ([], ["10.9.9.7", "10.9.9.8"]):
            subprocess.run(["nft", "-c", "-f", "-"], input=helper.ruleset(ips), text=True, check=True)
