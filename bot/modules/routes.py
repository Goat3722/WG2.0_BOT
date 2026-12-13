"""Маршруты прямо из чата: категория целиком одним файлом."""
from aiogram import F, Router
from aiogram.types import BufferedInputFile, CallbackQuery

from bot.core.routes import Routes, server_ip
from bot.core.service import Invalid
from bot.core.ui import esc, kb, show

router = Router()
MENU = [("🧭 Маршруты", "rt")]
routes = Routes(server_ip())


@router.callback_query(F.data == "rt")
async def categories(cb: CallbackQuery):
    await cb.answer()
    try:
        groups = await routes.catalog()
    except Invalid as exc:
        await show(cb, esc(str(exc)), kb([("🔄 Ещё раз", "rt"), ("🏠 Меню", "menu")]))
        return
    buttons = [(f"{g['title']} · {len(g['sites'])}", f"rt:{g['id']}") for g in groups]
    await show(cb, "<b>Маршруты для роутера</b>\nНажмите категорию: придёт файл .bat с её названием.\n"
                   "Отдельные сервисы выбираются в панели.",
               kb(*[buttons[i:i + 2] for i in range(0, len(buttons), 2)], [("🏠 Меню", "menu")]))


@router.callback_query(F.data.startswith("rt:"))
async def send(cb: CallbackQuery, db):
    await cb.answer("Готовлю файл…")
    try:
        group = next((g for g in await routes.catalog() if g["id"] == cb.data[3:]), None)
        if group is None:
            raise Invalid("Такой категории больше нет")
        files, caption = await routes.build(group["sites"], "bat")
    except Invalid as exc:
        await cb.message.answer(esc(str(exc)))
        return
    for name, content in files:
        await cb.message.answer_document(BufferedInputFile(content, filename=name), caption=esc(caption))
        db.log(cb.from_user.id, "routes", name)
