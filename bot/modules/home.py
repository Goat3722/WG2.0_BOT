"""Оформление главного экрана: название, подпись, блоки. Только владелец."""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot.core import dashboard
from bot.core.service import Invalid
from bot.core.ui import esc, kb, show

router = Router()
MENU = []
OWNER_MENU = [("🎨 Оформление", "look")]


class Look(StatesGroup):
    title = State()
    note = State()


def screen(db):
    p = dashboard.prefs(db)
    toggles = [(f"{'✅' if key in p['blocks'] else '▫️'} {label}", f"look:t:{key}")
               for key, label in dashboard.BLOCKS.items()]
    return (f"<b>Оформление главного экрана</b>\n\nНазвание: {esc(p['title'])}\n"
            f"Подпись: {esc(p['note'] or 'нет')}\n\nОтметьте, что показывать:",
            kb([("✏️ Название", "look:title"), ("📝 Подпись", "look:note")],
               *[toggles[i:i + 2] for i in range(0, len(toggles), 2)], [("🏠 Меню", "menu")]))


@router.callback_query(F.data.startswith("look"))
async def look(cb: CallbackQuery, role, db, state: FSMContext):
    if role != "owner":
        await cb.answer("Только для владельца", show_alert=True)
        return
    await cb.answer()
    await state.clear()
    if cb.data in ("look:title", "look:note"):
        field = cb.data.split(":")[1]
        await state.set_state(getattr(Look, field))
        ask = ("Напишите название, до 40 знаков." if field == "title"
               else "Напишите подпись под названием, до 200 знаков.")
        await show(cb, ask + " Знак <code>-</code> вернёт как было.", kb([("✖️ Отмена", "look")]))
        return
    if cb.data.startswith("look:t:"):
        key = cb.data[7:]
        blocks = dashboard.prefs(db)["blocks"]
        if key in dashboard.BLOCKS:
            dashboard.save(db, blocks=[b for b in blocks if b != key] if key in blocks else [*blocks, key])
    await show(cb, *screen(db))


@router.message(Look.title, F.text, ~F.text.startswith("/"))
@router.message(Look.note, F.text, ~F.text.startswith("/"))
async def save_text(message: Message, role, db, state: FSMContext):
    if role != "owner":
        return
    field = (await state.get_state()).split(":")[1]
    value = "" if message.text.strip() == "-" else message.text
    try:
        dashboard.save(db, **{field: value})
    except Invalid as exc:
        await message.answer(str(exc), reply_markup=kb([("✖️ Отмена", "look")]))
        return
    await state.clear()
    db.log(message.from_user.id, "look", field)
    text, markup = screen(db)
    await message.answer(text, reply_markup=markup)
