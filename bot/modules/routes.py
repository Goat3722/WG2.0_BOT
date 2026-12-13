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
    await show(cb, "<b>Маршруты для роутера</b>\nВыберите категорию.",
               kb(*[buttons[i:i + 2] for i in range(0, len(buttons), 2)], [("🏠 Меню", "menu")]))


async def find(group_id: str) -> dict:
    group = next((g for g in await routes.catalog() if g["id"] == group_id), None)
    if group is None:
        raise Invalid("Такой категории больше нет")
    return group


@router.callback_query(F.data.startswith("rt:"))
async def services(cb: CallbackQuery):
    await cb.answer()
    try:
        group = await find(cb.data[3:])
    except Invalid as exc:
        await show(cb, esc(str(exc)), kb([("🧭 К категориям", "rt")]))
        return
    # Telegram: не больше 100 кнопок и 64 байт в callback_data
    buttons = [(site, f"rv:{site}") for site in group["sites"] if len(site.encode()) <= 60][:90]
    await show(cb, f"<b>{esc(group['title'])}</b>\nНажмите сервис — придёт файл с его названием.",
               kb([("📥 Вся категория одним файлом", f"rta:{group['id']}")],
                  *[buttons[i:i + 2] for i in range(0, len(buttons), 2)],
                  [("🧭 К категориям", "rt"), ("🏠 Меню", "menu")]))


@router.callback_query(F.data.startswith(("rta:", "rv:")))
async def send(cb: CallbackQuery, db):
    await cb.answer("Готовлю файл…")
    kind, value = cb.data.split(":", 1)
    try:
        sites = (await find(value))["sites"] if kind == "rta" else [value]
        files, caption = await routes.build(sites, "bat")
    except Invalid as exc:
        await cb.message.answer(esc(str(exc)))
        return
    for name, content in files:
        await cb.message.answer_document(BufferedInputFile(content, filename=name), caption=esc(caption))
        db.log(cb.from_user.id, "routes", name)
