"""Запуск. Новая функция = новый файл в modules/ с router и MENU."""
import asyncio
import importlib
import logging
import pkgutil
import time

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ErrorEvent, InlineKeyboardButton, Message, WebAppInfo

from bot import modules
from bot.core import config as config_mod
from bot.core import dashboard
from bot.core.access import Access
from bot.core.db import DB
from bot.core.helper import Helper, HelperError
from bot.core.ui import esc, kb, show

log = logging.getLogger("awg-bot")


def load_modules() -> list:
    names = sorted(m.name for m in pkgutil.iter_modules(modules.__path__))
    return [importlib.import_module(f"bot.modules.{n}") for n in names]


def build_menu(mods, role: str, domain: str = ""):
    pairs = lambda items: [items[i:i + 2] for i in range(0, len(items), 2)]
    rows = pairs([item for m in mods for item in m.MENU] + [("🔄 Обновить", "menu")])
    if role == "owner":
        rows += pairs([item for m in mods for item in getattr(m, "OWNER_MENU", [])])
    markup = kb(*rows)
    if domain:
        markup.inline_keyboard.insert(0, [InlineKeyboardButton(
            text="✨ Открыть панель", style="primary", web_app=WebAppInfo(url=f"https://{domain}/"))])
    return markup


async def home_text(role, db, config, helper) -> str:
    try:
        return dashboard.text(await dashboard.summary(role, db, config, helper))
    except HelperError as exc:  # меню должно открываться, даже если VPN сломан
        return f"<b>{esc(dashboard.prefs(db)['title'])}</b>\n\n❌ {esc(str(exc))}"


def core_router(mods) -> Router:
    router = Router()

    @router.message(Command("start", "menu", "cancel"))
    async def start(message: Message, role: str, state: FSMContext, config, db, helper):
        await state.clear()
        await message.answer(await home_text(role, db, config, helper),
                             reply_markup=build_menu(mods, role, config.domain))

    @router.callback_query(F.data == "menu")
    async def menu(cb: CallbackQuery, role: str, state: FSMContext, config, db, helper):
        await state.clear()
        await cb.answer()
        await show(cb, await home_text(role, db, config, helper), build_menu(mods, role, config.domain))

    return router


def build_dispatcher(config, db, helper) -> Dispatcher:
    dp = Dispatcher(config=config, db=db, helper=helper)
    access = Access(config.owner_id, db)
    dp.message.outer_middleware(access)
    dp.callback_query.outer_middleware(access)
    mods = load_modules()
    dp.include_router(core_router(mods))
    for m in mods:
        m.router._parent_router = None  # чтобы диспетчер можно было собрать заново в тестах
        dp.include_router(m.router)

    @dp.errors()
    async def on_error(event: ErrorEvent):
        exc = event.exception
        log.error("Ошибка обработчика: %s", type(exc).__name__,
                  exc_info=None if isinstance(exc, (HelperError, TelegramAPIError)) else exc)
        update = event.update
        message = update.message or (update.callback_query and update.callback_query.message)
        if message:
            detail = str(exc) if isinstance(exc, HelperError) else "подробности в журнале сервера"
            await message.answer(f"❌ Ошибка: {esc(detail)}", reply_markup=kb([("🏠 Меню", "menu")]))

    return dp


async def reaper(bot: Bot, db: DB):
    """Удаляет сообщения с конфигами; очередь в базе переживает перезапуск бота."""
    while True:
        for chat_id, message_id in db.due(int(time.time())):
            try:
                await bot.delete_message(chat_id, message_id)
            except TelegramAPIError as exc:
                log.warning("Не удалось удалить сообщение: %s", type(exc).__name__)
                if "network" in type(exc).__name__.lower():
                    continue  # повторим позже
            db.forget(chat_id, message_id)
        await asyncio.sleep(20)


class Redact(logging.Formatter):
    def __init__(self, secret: str):
        super().__init__("%(levelname)s %(name)s: %(message)s")
        self.secret = secret

    def format(self, record):
        return super().format(record).replace(self.secret, "***")


async def run():
    config = config_mod.load()
    handler = logging.StreamHandler()
    handler.setFormatter(Redact(config.token))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    db = DB(config.db_path)
    bot = Bot(config.token, default=DefaultBotProperties(parse_mode="HTML"))
    dp = build_dispatcher(config, db, Helper(config.helper))
    ctx = {"bot": bot, "config": config, "db": db, "helper": dp["helper"]}
    tasks = [asyncio.create_task(reaper(bot, db))]
    # Модуль с функцией background получает свою фоновую задачу
    tasks += [asyncio.create_task(m.background(**ctx))
              for m in load_modules() if hasattr(m, "background")]
    try:
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    finally:
        for task in tasks:
            task.cancel()


if __name__ == "__main__":
    asyncio.run(run())
