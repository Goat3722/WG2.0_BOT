import asyncio

import pytest

from bot.core.db import DB
from bot.modules import alerts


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




def test_cert(db):
    box, now = Box(), 1_000_000
    check = lambda until: asyncio.run(alerts.check_cert(until, now, box, db))
    check(None)                      # только что подключили домен
    check(now + 90 * 86400)
    assert box.texts == []
    for _ in range(3):
        check(now + 3 * 86400)       # не продлился
    check(now + 90 * 86400)
    assert [t[0] for t in box.texts] == ["⚠", "🟢"]
