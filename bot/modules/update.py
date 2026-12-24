"""Обновление бота из релизов GitHub: кнопка владельцу и сообщение о новой версии."""
import asyncio
import logging

from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot.core import version
from bot.core.helper import HelperError
from bot.core.notify import notify
from bot.core.service import Invalid
from bot.core.ui import esc, kb, show

router = Router()
MENU = []
OWNER_MENU = [("⬆️ Обновление", "upd")]
log = logging.getLogger("awg-bot")


def plain(notes: str) -> str:
    return notes.replace("**", "").replace("`", "").strip()


@router.callback_query(F.data.in_({"upd", "upd?", "upd!"}))
async def update(cb: CallbackQuery, role, db, helper):
    if role != "owner":
        await cb.answer("Только для владельца", show_alert=True)
        return
    await cb.answer()
    back = [("🏠 Меню", "menu")]
    if cb.data == "upd?":
        await show(cb, "Обновить бота? Он перезапустится, это 1–3 минуты. VPN и клиенты продолжат работать.",
                   kb([("✅ Да", "upd!"), ("✖️ Отмена", "upd")]))
        return
    if cb.data == "upd!":
        try:
            await helper.change("update")
        except HelperError as exc:
            await show(cb, f"❌ {esc(str(exc))}", kb(back))
            return
        db.log(cb.from_user.id, "update")
        await show(cb, "⏳ Обновляю. Когда закончу, пришлю сообщение.", kb(back))
        return
    try:
        info = await version.latest()
    except Invalid as exc:
        await show(cb, f"Версия: {esc(version.CURRENT)}\n{esc(str(exc))}", kb([("🔄 Ещё раз", "upd")], back))
        return
    if not info["available"]:
        await show(cb, f"У вас последняя версия: <b>{esc(info['current'])}</b>.",
                   kb([("🔄 Проверить ещё раз", "upd")], back))
        return
    await show(cb, f"Доступна версия <b>{esc(info['latest'])}</b>, у вас {esc(info['current'])}.\n\n"
                   f"<blockquote expandable>{esc(plain(info['notes']))}</blockquote>",
               kb([(f"⬆️ Обновить до {info['latest']}", "upd?")], back))


async def announce(bot, config, db) -> None:
    """О каждой новой версии владелец узнаёт один раз."""
    info = await version.latest()
    if info["available"] and db.get("update_told") != info["latest"]:
        if await notify(bot, config, db, f"⬆️ Вышла версия {esc(info['latest'])}. "
                                         "Обновить: /start → «Обновление»."):
            db.set("update_told", info["latest"])


async def background(bot, config, db, helper):
    while True:
        await asyncio.sleep(600)
        try:
            await announce(bot, config, db)
        except Exception as exc:  # фоновая задача не должна умирать
            log.warning("Проверка новой версии: %s", type(exc).__name__)
        await asyncio.sleep(86400)
