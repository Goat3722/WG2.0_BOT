"""Бэкап: ежедневно и по кнопке, только владельцу и только под паролем."""
import asyncio
import logging
import time

from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot.core.backup import send_backup, send_installer
from bot.core.helper import HelperError
from bot.core.notify import notify
from bot.core.ui import esc, kb, show

router = Router()
MENU = []
OWNER_MENU = [("💾 Бэкап", "bk")]
log = logging.getLogger("awg-bot")


def hour_of(config, db) -> int:
    return int(db.get("backup_hour") or config.backup_hour)


@router.callback_query(F.data.in_({"bk", "bk!", "bk:inst"}))
async def menu(cb: CallbackQuery, role, bot, config, db, helper):
    if role != "owner":
        await cb.answer("Только для владельца", show_alert=True)
        return
    await cb.answer()
    if cb.data == "bk":
        await show(cb, f"Бэкап приходит каждый день после {hour_of(config, db)}:00 (время сервера).\n"
                       f"Последний: {esc(db.get('backup_last') or 'ещё не было')}\n\n"
                       "Пароль бэкапа задаётся в приложении: Настройки.",
                   kb([("💾 Сделать сейчас", "bk!")], [("📦 Установщик для друга", "bk:inst")],
                      [("🏠 Меню", "menu")]))
    elif cb.data == "bk!":
        await send_backup(bot, config, helper)
        db.set("backup_last", time.strftime("%d.%m.%Y %H:%M"))
        db.log(cb.from_user.id, "backup")
    else:
        await send_installer(bot, cb.from_user.id)
        db.log(cb.from_user.id, "installer")


async def daily(now: time.struct_time, bot, config, db, helper) -> None:
    today = time.strftime("%Y-%m-%d", now)
    if now.tm_hour < hour_of(config, db) or db.get("backup_day") == today:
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
