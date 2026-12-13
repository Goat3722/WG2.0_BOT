"""Состояние сервера и перезапуск VPN."""
from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot.core.system import system_info
from bot.core.ui import duration, esc, kb, show, size

router = Router()
MENU = [("🖥 Сервер", "srv")]


def render(check: dict, info: dict) -> str:
    service = check.get("service", {}).get("active")
    lines = [
        f"{'🟢' if service and check.get('ok') else '🔴'} <b>VPN</b>: "
        f"{'работает' if service else 'не запущен'}",
        f"Протокол {esc(str(check.get('protocol')))}, "
        f"порт {check.get('port', {}).get('number')}/udp",
        f"Адрес: <code>{esc(str(check.get('endpoint')))}</code>",
        f"Клиентов: {check.get('clients', {}).get('total')}",
        "",
        f"Нагрузка: {info['load'][0]:.2f} (ядер: {info['cpus']})",
        f"Память: {size(info['mem_used'])} из {size(info['mem_total'])}",
        f"Диск: {size(info['disk_used'])} из {size(info['disk_total'])}",
        f"Аптайм: {duration(info['uptime'])}",
    ]
    if info["reboot"]:
        lines.append("⚠️ Нужна перезагрузка после обновления")
    return "\n".join(lines)


@router.callback_query(F.data == "srv")
async def status(cb: CallbackQuery, helper):
    await cb.answer()
    await show(cb, render(await helper.query("check"), system_info()),
               kb([("🔄 Обновить", "srv"), ("♻️ Перезапустить VPN", "rs?")], [("🏠 Меню", "menu")]))


@router.callback_query(F.data == "rs?")
async def restart_ask(cb: CallbackQuery):
    await cb.answer()
    await show(cb, "Перезапустить VPN? Клиенты ненадолго отключатся, счётчики трафика обнулятся.",
               kb([("✅ Да", "rs!"), ("✖️ Отмена", "srv")]))


@router.callback_query(F.data == "rs!")
async def restart(cb: CallbackQuery, helper, db):
    await cb.answer("Перезапускаю…")
    await show(cb, "⏳ Перезапускаю VPN…")
    result = await helper.change("restart")
    ok = bool(result.get("ok") and result.get("active"))
    db.log(cb.from_user.id, "restart", "", "ok" if ok else "fail")
    await show(cb, "✅ VPN перезапущен." if ok else "❌ VPN не поднялся.",
               kb([("🖥 Сервер", "srv"), ("🏠 Меню", "menu")]))
