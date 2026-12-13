import html
import time

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

esc = html.escape


# Telegram даёт три цвета: primary (синий), success (зелёный), danger (красный)
# Один цвет для разделов, зелёный только для «создать», красный для опасного
STYLES = (("rm", "danger"), ("off:", "danger"), ("rs", "danger"), ("on:", "success"), ("add", "success"),
          ("rg!", "success"), ("bk", "primary"), ("cl:", "primary"), ("cfg:", "primary"), ("srv", "primary"),
          ("rt", "primary"), ("stat", "primary"), ("adm", "primary"), ("c:", None))


def style_of(data: str) -> str | None:
    return next((style for prefix, style in STYLES if data.startswith(prefix)), None)


def kb(*rows) -> InlineKeyboardMarkup:
    """rows: списки пар (текст, callback_data). Цвет кнопки определяется действием."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=d, style=style_of(d)) for t, d in row] for row in rows])


async def show(callback, text: str, markup=None) -> None:
    try:
        await callback.message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as exc:
        if "not modified" not in str(exc):
            await callback.message.answer(text, reply_markup=markup)


def size(n: int) -> str:
    value = float(n)
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if value < 1024:
            return f"{value:.0f} {unit}" if unit == "Б" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} ТБ"


def duration(seconds: int) -> str:
    days, rest = divmod(int(seconds), 86400)
    hours, rest = divmod(rest, 3600)
    if days:
        return f"{days} д {hours} ч"
    if hours:
        return f"{hours} ч {rest // 60} мин"
    return f"{rest // 60} мин"


def ago(ts: int, now: float | None = None) -> str:
    if not ts:
        return "не было"
    return duration(max(0, (now or time.time()) - ts)) + " назад"


def online(last_handshake: int, now: float | None = None) -> bool:
    return bool(last_handshake) and (now or time.time()) - last_handshake < 180
