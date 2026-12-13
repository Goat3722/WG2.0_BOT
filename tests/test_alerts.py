import asyncio
import base64
import json
import shutil
import subprocess
import time

import pytest

from bot.core.config import Config
from bot.core.db import DB
from bot.modules import alerts, backup
from tests.test_bot import OWNER, Env
from tests.test_helper import helper


class Box:
    def __init__(self, ok=True):
        self.texts, self.ok = [], ok

    async def __call__(self, text):
        self.texts.append(text)
        return self.ok


@pytest.fixture
def db(tmp_path):
    return DB(str(tmp_path / "a.sqlite"))


def test_vpn_down_once_and_recovery(db):
    box = Box()
    for up in (True, False, True, False, False, False, True, True):
        asyncio.run(alerts.check_vpn(up, box, db))
    assert [t[0] for t in box.texts] == ["🔴", "🟢"]


def test_undelivered_alert_is_retried(db):
    box = Box(ok=False)
    for _ in range(3):
        asyncio.run(alerts.check_vpn(False, box, db))
    assert len(box.texts) == 2


def test_disk_and_reboot(db):
    box = Box()
    for percent, reboot in ((50, False), (90, True), (91, True), (84, True), (83, False), (90, False)):
        asyncio.run(alerts.check_host(percent, reboot, 85, box, db))
    assert len(box.texts) == 3


def test_expiry(db):
    box, now = Box(), 1_000_000
    check = lambda clients, at: asyncio.run(alerts.check_clients(clients, at, box, db))
    week = [{"name": "week", "expires_at": now + 7 * 86400}]
    check(week + [{"name": "hour", "expires_at": now + 3600}], now)
    assert box.texts == []
    check(week, now + 6 * 86400 + 60)   # hour истёк и удалён, week истекает
    check(week, now + 6 * 86400 + 360)
    assert len(box.texts) == 2
    check([], now + 8 * 86400)
    assert "week" in box.texts[-1] and len(box.texts) == 3


def test_manual_removal_is_silent(db):
    box = Box()
    asyncio.run(alerts.check_clients([{"name": "a", "expires_at": 10_000_000}], 0, box, db))
    asyncio.run(alerts.check_clients([], 100, box, db))
    assert box.texts == []


def test_backup_button_owner_only(tmp_path):
    env = Env(tmp_path)
    env.db.add_admin(200)
    env.press(200, "bk!")
    assert env.helper.calls == []
    env.press(OWNER, "bk")
    assert "не настроено" in env.texts()


def test_daily_backup_once_a_day(tmp_path):
    env = Env(tmp_path)

    async def change(*args):
        env.helper.calls.append(args)
        return {"ok": True, "name": "b.age", "data": base64.b64encode(b"x").decode()}
    env.helper.change = change
    config = Config("1:test", OWNER, "", 300, backup_enabled=True)
    early = time.strptime("2027-01-01 03:00", "%Y-%m-%d %H:%M")
    later = time.strptime("2027-01-01 05:00", "%Y-%m-%d %H:%M")
    for now in (early, later, later):
        asyncio.run(backup.daily(now, env.bot, config, env.db, env.helper))
    assert env.helper.calls == [("backup",)]


@pytest.mark.skipif(not shutil.which("age"), reason="нет age")
def test_backup_encrypts_and_decrypts(tmp_path, monkeypatch):
    key = tmp_path / "key"
    subprocess.run(["age-keygen", "-o", str(key)], check=True, capture_output=True)
    public = subprocess.run(["age-keygen", "-y", str(key)], check=True,
                            capture_output=True, text=True).stdout.strip()
    (tmp_path / "backups").mkdir()
    archive = tmp_path / "backups" / "awg_backup_2027-01-01_00-00-00.000.tar.gz"
    archive.write_bytes(b"secret keys")
    (tmp_path / "env").write_text(f"BACKUP_AGE_RECIPIENT={public}\n")
    monkeypatch.setattr(helper, "AWG_DIR", str(tmp_path))
    monkeypatch.setattr(helper, "ENV_FILE", str(tmp_path / "env"))
    monkeypatch.setattr(helper, "run_manage",
                        lambda *a: json.dumps({"ok": True, "path": str(archive)}))
    data = base64.b64decode(helper.backup()["data"])
    assert b"secret keys" not in data
    plain = subprocess.run(["age", "-d", "-i", str(key)], input=data, check=True,
                           capture_output=True).stdout
    assert plain == b"secret keys"
    (tmp_path / "env").write_text("BACKUP_AGE_RECIPIENT=\n")
    with pytest.raises(helper.Refused):
        helper.backup()
