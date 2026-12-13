"""Бэкап: ежедневно и по кнопке, только владельцу и только зашифрованный."""
import asyncio
import base64
import logging
import time

from aiogram import F, Router
from aiogram.types import BufferedInputFile, CallbackQuery

from bot.core.helper import HelperError
from bot.core.notify import notify
from bot.core.ui import esc, kb, show

router = Router()
MENU = []
OWNER_MENU = [("💾 Бэкап", "bk")]
log = logging.getLogger("awg-bot")

NO_KEY = ("Шифрование бэкапов не настроено.\n\nНа своём компьютере выполните "
          "<code>age-keygen -o awg-backup.key</code> и впишите открытый ключ "
          "(строка <code>age1…</code>) в <code>BACKUP_AGE_RECIPIENT</code> в "
          "<code>/etc/awg-bot/env</code>, затем перезапустите бота. Файл ключа храните у себя.")


async def send_backup(bot, config, helper) -> None:
    data = await helper.change("backup")
    await bot.send_document(
        config.owner_id,
        BufferedInputFile(base64.b64decode(data["data"]), filename=data["name"]),
        caption="Бэкап VPN, зашифрован. Расшифровать: <code>age -d -i awg-backup.key</code>")


@router.callback_query(F.data.in_({"bk", "bk!"}))
async def menu(cb: CallbackQuery, role, bot, config, db, helper):
    if role != "owner":
        await cb.answer("Только для владельца", show_alert=True)
        return
    await cb.answer()
    if not config.backup_enabled:
        await show(cb, NO_KEY, kb([("🏠 Меню", "menu")]))
        return
    if cb.data == "bk":
        last = db.get("backup_last") or "ещё не было"
        await show(cb, f"Бэкап приходит каждый день после {config.backup_hour}:00 "
                       f"(время сервера).\nПоследний: {esc(last)}",
                   kb([("💾 Сделать сейчас", "bk!")], [("🏠 Меню", "menu")]))
        return
    await send_backup(bot, config, helper)
    db.set("backup_last", time.strftime("%d.%m.%Y %H:%M"))
    db.log(cb.from_user.id, "backup")


async def daily(now: time.struct_time, bot, config, db, helper) -> None:
    today = time.strftime("%Y-%m-%d", now)
    if not config.backup_enabled or now.tm_hour < config.backup_hour or db.get("backup_day") == today:
        return
    try:
        await send_backup(bot, config, helper)
    except Exception as exc:
        log.error("Ежедневный бэкап: %s", type(exc).__name__)
        if db.get("backup_failed") != today:
            detail = esc(str(exc)) if isinstance(exc, HelperError) else "см. журнал сервера"
            if await notify(bot, config, db, f"❌ Ежедневный бэкап не получился: {detail}"):
                db.set("backup_failed", today)
        return  # повторим на следующем круге
    db.set("backup_day", today)
    db.set("backup_last", time.strftime("%d.%m.%Y %H:%M", now))
    db.log(config.owner_id, "backup", "daily")


async def background(bot, config, db, helper):
    while True:
        await daily(time.localtime(), bot, config, db, helper)
        await asyncio.sleep(600)
