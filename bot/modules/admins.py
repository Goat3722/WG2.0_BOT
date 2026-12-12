"""Админы: управляет только владелец."""
from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from bot.core.ui import kb, show

router = Router()
MENU = []
OWNER_MENU = [("🛡 Админы", "adm")]


def render(db, owner_id: int) -> str:
    ids = "\n".join(f"• <code>{i}</code>" for i in db.admins()) or "нет"
    return (f"Владелец: <code>{owner_id}</code>\nАдмины:\n{ids}\n\n"
            "Добавить: <code>/admin_add ID</code>\nУдалить: <code>/admin_del ID</code>\n"
            "Свой ID человек увидит, отправив боту /start.")


@router.callback_query(F.data == "adm")
async def admins_menu(cb: CallbackQuery, role, db, config):
    if role != "owner":
        await cb.answer("Только для владельца", show_alert=True)
        return
    await cb.answer()
    await show(cb, render(db, config.owner_id), kb([("🏠 Меню", "menu")]))


@router.message(Command("admins", "admin_add", "admin_del"))
async def admins_cmd(message: Message, command: CommandObject, role, db, config):
    if role != "owner":
        await message.answer("Только для владельца.")
        return
    if command.command == "admins":
        await message.answer(render(db, config.owner_id))
        return
    arg = (command.args or "").strip()
    if not (arg.isascii() and arg.isdigit() and len(arg) <= 15):
        await message.answer(f"Нужен числовой ID: <code>/{command.command} 123456</code>")
        return
    uid = int(arg)
    if uid == config.owner_id:
        await message.answer("Это ID владельца, он задаётся в файле настроек.")
        return
    if command.command == "admin_add":
        db.add_admin(uid)
        text = "Добавлен."
    else:
        text = "Удалён." if db.del_admin(uid) else "Такого админа нет."
    db.log(message.from_user.id, command.command, arg, text)
    await message.answer(text)
