"""Раз в минуту копит трафик и время онлайн, следит за лимитами."""
import asyncio
import logging
import time

from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot.core import dashboard
from bot.core.notify import notify
from bot.core.service import Service
from bot.core.ui import duration, esc, kb, show, size

router = Router()
MENU = [("📊 Статистика", "stat")]
log = logging.getLogger("awg-bot")


@router.callback_query(F.data == "stat")
async def statistics(cb: CallbackQuery, role, db, config, helper):
    await cb.answer()
    s = await dashboard.summary(role, db, config, helper)
    used = sorted(s["clients"], key=lambda c: c["month_rx"] + c["month_tx"], reverse=True)[:10]
    rows = "\n".join(f"{i}. <b>{esc(c['name'])}</b>\n    {size(c['month_rx'] + c['month_tx'])} · в сети {duration(c['month_online'])}"
                     for i, c in enumerate(used, 1)) or "Клиентов пока нет"
    days = "\n".join(f"{d['day'][8:]}.{d['day'][5:7]} — {size(d['rx'] + d['tx'])}" for d in reversed(s["history"][-7:]))
    await show(cb, f"<b>Статистика</b>\n\nСегодня: {size(s['today'])}\nЗа 7 дней: {size(s['week'])}\n"
                   f"За месяц: {size(s['month'])}\n\n<blockquote expandable><b>По дням</b>\n{days}</blockquote>\n"
                   f"<blockquote expandable><b>Клиенты за месяц</b>\n{rows}</blockquote>",
               kb([("🔄 Обновить", "stat"), ("🏠 Меню", "menu")]))


async def background(bot, config, db, helper):
    service, pruned = Service(helper, db), None
    while True:
        try:
            if pruned != time.strftime("%Y-%m-%d"):
                db.prune(time.time())
                pruned = time.strftime("%Y-%m-%d")
            await service.collect()
            for name, blocked in await service.enforce_limits():
                text = (f"⛔️ <b>{esc(name)}</b> исчерпал лимит трафика и отключён." if blocked
                        else f"✅ <b>{esc(name)}</b> снова включён: лимит не превышен.")
                await notify(bot, config, db, text)
        except Exception as exc:  # фоновая задача не должна умирать
            log.error("Учёт трафика: %s", type(exc).__name__)
        await asyncio.sleep(60)
