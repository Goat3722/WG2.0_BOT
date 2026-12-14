"""Мини-приложение: веб-сервер на localhost (HTTPS даёт Caddy) и кнопка меню в чате."""
import asyncio
import logging

from aiogram import Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import MenuButtonDefault, MenuButtonWebApp, WebAppInfo
from aiohttp import web

from bot.web.server import build_app

router = Router()
MENU = []
log = logging.getLogger("awg-bot")


async def set_buttons(bot, config, db) -> None:
    # Без домена кнопку нужно сбросить: Telegram помнит ту, что поставила прежняя установка
    button = (MenuButtonWebApp(text="Панель", web_app=WebAppInfo(url=f"https://{config.domain}/"))
              if config.domain else MenuButtonDefault())
    for uid in [config.owner_id, *db.admins()]:
        try:
            await bot.set_chat_menu_button(chat_id=uid, menu_button=button)
        except TelegramAPIError as exc:
            log.warning("Кнопка меню: %s", type(exc).__name__)


async def background(bot, config, db, helper):
    if not config.domain:
        await set_buttons(bot, config, db)
        return
    runner = web.AppRunner(build_app(bot, config, db, helper), access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", config.web_port).start()
        known = None
        while True:  # новые админы получают кнопку без перезапуска
            if known != db.admins():
                known = db.admins()
                await set_buttons(bot, config, db)
            await asyncio.sleep(60)
    finally:
        await runner.cleanup()
