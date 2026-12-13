"""Раз в минуту копит трафик и время онлайн, следит за лимитами."""
import asyncio
import logging

from aiogram import Router

from bot.core.notify import notify
from bot.core.service import Service
from bot.core.ui import esc

router = Router()
MENU = []
log = logging.getLogger("awg-bot")


async def background(bot, config, db, helper):
    service = Service(helper, db)
    while True:
        try:
            await service.collect()
            for name, blocked in await service.enforce_limits():
                text = (f"⛔️ <b>{esc(name)}</b> исчерпал лимит трафика и отключён." if blocked
                        else f"✅ <b>{esc(name)}</b> снова включён: лимит не превышен.")
                await notify(bot, config, db, text)
        except Exception as exc:  # фоновая задача не должна умирать
            log.error("Учёт трафика: %s", type(exc).__name__)
        await asyncio.sleep(60)
