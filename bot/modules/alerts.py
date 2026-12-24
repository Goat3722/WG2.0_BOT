"""Уведомления: VPN, диск, перезагрузка, сертификат, сроки клиентов. Что уже сообщено, хранится в базе."""
import asyncio
import json
import logging
import os
import shutil
import time

from aiogram import Router

from bot.core import cert
from bot.core.notify import notify
from bot.core.ui import duration, esc

router = Router()
MENU = []
log = logging.getLogger("awg-bot")
DAY = 86400
CERT_WARN = 14 * DAY  # Caddy продлевает примерно за месяц: если осталось меньше, что-то сломалось


async def vpn_up() -> bool:
    proc = await asyncio.create_subprocess_exec(
        "/usr/bin/systemctl", "is-active", "--quiet", "awg-quick@awg0")
    # Служба oneshot остаётся «active», даже если интерфейс пропал
    return await proc.wait() == 0 and os.path.exists("/sys/class/net/awg0")


def disk_percent() -> int:
    disk = shutil.disk_usage("/")
    return round(disk.used * 100 / (disk.used + disk.free))


async def check_vpn(up: bool, send, db):
    if up:
        if db.get("vpn") == "down" and not await send("🟢 VPN снова работает."):
            return
        db.set("vpn", None)
    elif db.get("vpn") is None:
        db.set("vpn", "suspect")  # одна неудача может быть обычным перезапуском
    elif db.get("vpn") == "suspect":
        if await send("🔴 VPN не работает."):
            db.set("vpn", "down")


async def check_host(percent: int, reboot: bool, limit: int, send, db):
    if percent > limit:
        if not db.get("disk") and await send(f"⚠️ Диск заполнен на {percent}%."):
            db.set("disk", "1")
    elif percent <= limit - 2:
        db.set("disk", None)
    if not reboot:
        db.set("reboot", None)
    elif not db.get("reboot") and await send("⚠️ После обновления ожидается перезагрузка сервера."):
        db.set("reboot", "1")


async def check_cert(until: int | None, now: float, send, db):
    if until and until - now > CERT_WARN:
        if db.get("ssl") == "bad" and not await send("🟢 SSL-сертификат панели снова в порядке."):
            return
        db.set("ssl", None)
    elif db.get("ssl") is None:
        db.set("ssl", "suspect")  # сразу после смены домена сертификат ещё выпускается
    elif db.get("ssl") == "suspect":
        state = (f"истекает через {duration(max(0, until - now))}, а автопродление не сработало"
                 if until else "не получен или недействителен")
        if await send(f"⚠️ SSL-сертификат панели {state}. Проверьте, что домен указывает на сервер "
                      "и порты 80 и 443 открыты."):
            db.set("ssl", "bad")


async def check_clients(clients: list, now: float, send, db):
    known = json.loads(db.get("expiry") or "{}")  # имя -> [срок, предупреждён]
    current = {}
    for client in clients:
        name, expires = client["name"], client.get("expires_at")
        if not expires:
            continue
        old = known.get(name)
        if old and old[0] == expires:
            warned = old[1]
        else:
            warned = expires - now < DAY  # клиент на час или день: предупреждать незачем
        if not warned and expires - now < DAY:
            warned = await send(f"⏳ Срок клиента <b>{esc(name)}</b> истекает через "
                                f"{duration(max(0, expires - now))}.")
        current[name] = [expires, warned]
    names = {c["name"] for c in clients}
    for name, (expires, warned) in known.items():
        if name not in names and expires <= now:
            if not await send(f"🗑 Клиент <b>{esc(name)}</b> удалён: срок истёк."):
                current[name] = [expires, warned]
    db.set("expiry", json.dumps(current))


async def background(bot, config, db, helper):
    async def send(text):
        return await notify(bot, config, db, text)

    tick = 0
    while True:
        try:
            await check_vpn(await vpn_up(), send, db)
            await check_host(disk_percent(), os.path.exists("/var/run/reboot-required"),
                             config.disk_alert, send, db)
            if config.domain and tick % 60 == 5:  # раз в час
                await check_cert(await cert.expires_at(config.domain), time.time(), send, db)
            if tick % 5 == 0:
                await check_clients(await helper.query("list"), time.time(), send, db)
        except Exception as exc:  # фоновая задача не должна умирать
            log.error("Проверка уведомлений: %s", type(exc).__name__)
        tick += 1
        await asyncio.sleep(60)
