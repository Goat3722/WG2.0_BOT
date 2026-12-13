"""Клиенты: список, карточка, добавление, конфиг, перевыпуск, удаление."""
import base64
import re
import time

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from bot.core.helper import HelperError
from bot.core.service import Service
from bot.core.ui import ago, duration, esc, kb, online, show, size

router = Router()
MENU = [("👥 Клиенты", "cl:0"), ("➕ Добавить", "add")]
NAME_RE = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_-]{0,62}")
TERMS = {"0": "без срока", "1h": "1 час", "12h": "12 часов", "1d": "1 день",
         "7d": "7 дней", "30d": "30 дней", "4w": "4 недели"}
PAGE = 20


class Add(StatesGroup):
    name = State()
    term = State()


async def fetch(helper):
    clients = await helper.query("list")
    stats = {s["name"]: s for s in await helper.query("stats")}
    return sorted(clients, key=lambda c: c["name"].lower()), stats


@router.callback_query(F.data.startswith("cl:"))
async def listing(cb: CallbackQuery, helper, db, state: FSMContext):
    await state.clear()
    await cb.answer()
    clients, stats = await fetch(helper)
    pages = max(1, (len(clients) + PAGE - 1) // PAGE)
    page = min(int(cb.data[3:]), pages - 1)
    rows = []
    for c in clients[page * PAGE:(page + 1) * PAGE]:
        mark = "🟢" if online(stats.get(c["name"], {}).get("last_handshake", 0)) else "⚪️"
        rows.append([(f"{mark} {c['name']}", f"c:{db.ref(c['name'])}")])
    nav = []
    if page > 0:
        nav.append(("◀️", f"cl:{page - 1}"))
    if page < pages - 1:
        nav.append(("▶️", f"cl:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([("➕ Добавить", "add"), ("🏠 Меню", "menu")])
    active = sum(online(s.get("last_handshake", 0)) for s in stats.values())
    await show(cb, f"<b>Клиенты:</b> {len(clients)}, онлайн: {active}", kb(*rows))


async def client_name(cb: CallbackQuery, db) -> str | None:
    name = db.name_of(int(cb.data.split(":")[1]))
    if name is None:
        await cb.answer("Кнопка устарела, откройте список заново", show_alert=True)
    return name


@router.callback_query(F.data.startswith("c:"))
async def card(cb: CallbackQuery, helper, db):
    name = await client_name(cb, db)
    if name is None:
        return
    await cb.answer()
    client = next((c for c in await Service(helper, db).clients() if c["name"] == name), None)
    if client is None:
        await show(cb, f"Клиента <b>{esc(name)}</b> больше нет.", kb([("👥 К списку", "cl:0")]))
        return
    exp, blocked = client["expires_at"], client["blocked"]
    until = time.strftime("%d.%m.%Y %H:%M", time.localtime(exp)) if exp else "без срока"
    mark = "⛔️" if blocked else "🟢" if client["online"] else "⚪️"
    used = client["month_rx"] + client["month_tx"]
    limit = f" из {size(client['limit_bytes'])}" if client["limit_bytes"] else ""
    text = (f"{mark} <b>{esc(name)}</b>\n"
            + ("Отключён" + (": исчерпан лимит" if blocked == "limit" else "") + "\n" if blocked else "")
            + f"IP: <code>{esc(client['ip'])}</code>\n"
              f"Трафик за месяц: {size(used)}{limit}\n"
              f"Время в сети за месяц: {duration(client['month_online'])}\n"
              f"Последнее соединение: {ago(client['last_seen'])}\n"
              f"Действует до: {until}")
    ref = db.ref(name)
    await show(cb, text, kb(
        [("📄 Конфиг", f"cfg:{ref}"), ("🔁 Перевыпустить", f"rg?:{ref}")],
        [("▶️ Включить", f"on:{ref}") if blocked else ("⏸ Отключить", f"off:{ref}"), ("🗑 Удалить", f"rm?:{ref}")],
        [("🔄 Обновить", f"c:{ref}")],
        [("👥 К списку", "cl:0"), ("🏠 Меню", "menu")]))


@router.callback_query(F.data.startswith(("on:", "off:")))
async def toggle(cb: CallbackQuery, helper, db):
    name = await client_name(cb, db)
    if name is None:
        return
    blocked = cb.data.startswith("off")
    await Service(helper, db).block(name, blocked)
    db.log(cb.from_user.id, "block" if blocked else "unblock", name)
    await cb.answer("Отключён" if blocked else "Включён")
    await show(cb, f"<b>{esc(name)}</b>: {'отключён' if blocked else 'включён'}.",
               kb([("👤 Карточка", f"c:{db.ref(name)}"), ("👥 К списку", "cl:0")]))


async def send_config(message: Message, name: str, helper, db, config):
    """Конфиг содержит закрытый ключ, поэтому все сообщения потом удаляются."""
    data = await helper.query("files", name)
    delete_at = int(time.time()) + config.config_ttl
    sent = []

    def keep(msg):
        db.doom(msg.chat.id, msg.message_id, delete_at)
        sent.append(msg)

    raw = base64.b64decode
    keep(await message.answer_document(
        BufferedInputFile(raw(data["conf"]), filename=f"{name}.conf"),
        caption=f"{esc(name)}: файл для AmneziaWG"))
    if data.get("qr"):
        keep(await message.answer_photo(
            BufferedInputFile(raw(data["qr"]), filename=f"{name}.png"),
            caption="QR для приложения AmneziaWG"))
    if data.get("vpnuri"):
        uri = raw(data["vpnuri"]).decode().strip()
        if len(uri) <= 4000:
            keep(await message.answer(f"Для AmneziaVPN:\n<code>{esc(uri)}</code>"))
        else:
            keep(await message.answer_document(
                BufferedInputFile(uri.encode(), filename=f"{name}.vpnuri")))
    keep(await message.answer(
        f"Эти сообщения удалятся через {config.config_ttl // 60} мин. Сохраните конфиг сейчас."))


@router.callback_query(F.data.startswith("cfg:"))
async def resend(cb: CallbackQuery, helper, db, config):
    name = await client_name(cb, db)
    if name is None:
        return
    await cb.answer()
    await send_config(cb.message, name, helper, db, config)
    db.log(cb.from_user.id, "config", name)


@router.callback_query(F.data.startswith(("rm?:", "rg?:")))
async def confirm(cb: CallbackQuery, db):
    name = await client_name(cb, db)
    if name is None:
        return
    await cb.answer()
    ref = db.ref(name)
    if cb.data.startswith("rm?"):
        text, yes = f"Удалить <b>{esc(name)}</b>? Его конфиг перестанет работать.", f"rm!:{ref}"
    else:
        text, yes = (f"Перевыпустить конфиг <b>{esc(name)}</b>? "
                     "Старый может перестать работать.", f"rg!:{ref}")
    await show(cb, text, kb([("✅ Да", yes), ("✖️ Отмена", f"c:{ref}")]))


def succeeded(result: dict, status: str) -> bool:
    items = result.get("results") or []
    return bool(items) and items[0].get("status") == status


def failure(result: dict) -> str:
    items = result.get("results") or [{}]
    return str(items[0].get("status") or result.get("error") or "ошибка")


@router.callback_query(F.data.startswith(("rm!:", "rg!:")))
async def execute(cb: CallbackQuery, helper, db, config):
    name = await client_name(cb, db)
    if name is None:
        return
    await cb.answer("Выполняю…")
    remove = cb.data.startswith("rm!")
    command, expected = ("remove", "removed") if remove else ("regen", "regenerated")
    # Убираем кнопки подтверждения, чтобы повторное нажатие не запустило команду дважды
    await show(cb, f"⏳ {esc(name)}…")
    result = await helper.change(command, name)
    ok = succeeded(result, expected)
    if ok and remove:
        db.drop_client(name)
    db.log(cb.from_user.id, command, name, "ok" if ok else failure(result))
    if not ok:
        await show(cb, f"❌ Не получилось: {esc(failure(result))}", kb([("👥 К списку", "cl:0")]))
        return
    done = "удалён" if remove else "перевыпущен"
    await show(cb, f"✅ <b>{esc(name)}</b> {done}.", kb([("👥 К списку", "cl:0"), ("🏠 Меню", "menu")]))
    if not remove:
        await send_config(cb.message, name, helper, db, config)


@router.callback_query(F.data == "add")
async def add_start(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(Add.name)
    await show(cb, "Имя нового клиента: латиница, цифры, <code>_</code> и <code>-</code>.",
               kb([("✖️ Отмена", "menu")]))


@router.message(Add.name, F.text, ~F.text.startswith("/"))
async def add_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if not NAME_RE.fullmatch(name):
        await message.answer("Не подходит. Только латиница, цифры, _ и -, до 63 знаков, "
                             "не начинается с -.", reply_markup=kb([("✖️ Отмена", "menu")]))
        return
    await state.update_data(name=name)
    await state.set_state(Add.term)
    buttons = [(label, f"term:{key}") for key, label in TERMS.items()]
    await message.answer(
        f"Срок для <b>{esc(name)}</b>? По истечении срока клиент <b>удаляется</b>.",
        reply_markup=kb(*[buttons[i:i + 2] for i in range(0, len(buttons), 2)],
                        [("✖️ Отмена", "menu")]))


@router.callback_query(Add.term, F.data.startswith("term:"))
async def add_finish(cb: CallbackQuery, state: FSMContext, helper, db, config):
    term = cb.data[5:]
    name = (await state.get_data()).get("name")
    await state.clear()
    if term not in TERMS or not name:
        await cb.answer()
        return
    await cb.answer("Создаю…")
    await show(cb, f"⏳ Создаю {esc(name)}…")
    result = await helper.change("add", name, *([] if term == "0" else [term]))
    ok = succeeded(result, "created")
    if ok:
        db.drop_client(name)
    db.log(cb.from_user.id, "add", f"{name} {term}", "ok" if ok else failure(result))
    if not ok:
        reason = "такое имя уже есть" if failure(result) == "exists" else failure(result)
        await show(cb, f"❌ Не получилось: {esc(reason)}", kb([("➕ Ещё раз", "add"), ("🏠 Меню", "menu")]))
        return
    await show(cb, f"✅ <b>{esc(name)}</b> создан.",
               kb([("👤 Карточка", f"c:{db.ref(name)}"), ("🏠 Меню", "menu")]))
    try:
        await send_config(cb.message, name, helper, db, config)
    except HelperError as exc:
        await cb.message.answer(f"Клиент создан, но конфиг не отправлен: {esc(str(exc))}")
