"""Главный экран бота и панели: название, статистика, что показывать."""
import time

from bot.core.service import Invalid, Service, day, month_start
from bot.core.system import system_info
from bot.core.ui import duration, esc, size

DEFAULT_TITLE = "Управление VPN"
BLOCKS = {"clients": "Клиенты", "traffic": "Трафик", "top": "Кто больше расходует",
          "expiring": "Сроки", "server": "Сервер", "bot": "Бот и бэкап"}
OWNER_BLOCKS = ("bot",)
STARTED = time.time()


def prefs(db) -> dict:
    saved = db.get("blocks")
    return {"title": db.get("title") or DEFAULT_TITLE, "note": db.get("note") or "",
            "blocks": [b for b in BLOCKS if saved is None or b in saved.split(",")]}


def save(db, title=None, note=None, blocks=None) -> None:
    """Пустая строка возвращает значение по умолчанию. None не меняет."""
    for key, value, limit in (("title", title, 40), ("note", note, 200)):
        if value is not None:
            if not isinstance(value, str) or len(value.strip()) > limit:
                raise Invalid(f"Не длиннее {limit} знаков")
            db.set(key, " ".join(value.split()) or None)
    if blocks is not None:
        if not isinstance(blocks, list) or not set(map(str, blocks)) <= set(BLOCKS):
            raise Invalid("Неизвестный блок")
        db.set("blocks", ",".join(b for b in BLOCKS if b in blocks))


async def summary(role: str, db, config, helper) -> dict:
    service = Service(helper, db)
    check = await helper.query("check")
    clients = await service.clients()
    history = service.history()
    traffic = lambda days: sum(d["rx"] + d["tx"] for d in history[-days:])
    used = lambda c: c["month_rx"] + c["month_tx"]
    out = {
        **prefs(db),
        "ok": bool(check.get("service", {}).get("active") and check.get("ok")),
        "endpoint": str(check.get("endpoint")), "port": check.get("port", {}).get("number"),
        "protocol": str(check.get("protocol")), "system": system_info(),
        "total": len(clients), "online": [c["name"] for c in clients if c["online"]],
        "blocked": sum(bool(c["blocked"]) for c in clients),
        "today": traffic(1), "week": traffic(7), "month": sum(map(used, clients)),
        "month_online": sum(c["month_online"] for c in clients),
        "top": [[c["name"], used(c)] for c in sorted(clients, key=used, reverse=True)[:5] if used(c)],
        "expiring": sorted(([c["name"], c["expires_at"]] for c in clients if c["expires_at"]),
                           key=lambda x: x[1])[:5],
        "clients": clients, "history": history,
    }
    if role == "owner":
        since = int(time.time()) - 7 * 86400
        out["bot"] = {"uptime": time.time() - STARTED, "admins": len(db.admins()),
                      "backup_last": db.get("backup_last"),
                      "actions": sum(1 for row in db.journal(1000) if row[0] >= since)}
    else:
        out["blocks"] = [b for b in out["blocks"] if b not in OWNER_BLOCKS]
    return out


def text(s: dict) -> str:
    info, blocks, parts = s["system"], s["blocks"], []
    head = f"<b>{esc(s['title'])}</b>\n" + (f"<i>{esc(s['note'])}</i>\n" if s["note"] else "")
    head += f"{'🟢 VPN работает' if s['ok'] else '🔴 VPN не работает'} · без перезагрузки {duration(info['uptime'])}"
    if "clients" in blocks:
        names = ", ".join(esc(n) for n in s["online"][:6]) or "никого"
        parts.append(f"<b>Клиенты</b>\nВсего: {s['total']} · в сети: {len(s['online'])} · отключено: {s['blocked']}\n"
                     f"Сейчас: {names}")
    if "traffic" in blocks:
        parts.append(f"<b>Трафик</b>\nСегодня: {size(s['today'])}\nЗа 7 дней: {size(s['week'])}\n"
                     f"За месяц: {size(s['month'])} · в сети {duration(s['month_online'])}")
    if "top" in blocks and s["top"]:
        parts.append("<b>Больше всех за месяц</b>\n" +
                     "\n".join(f"{i}. {esc(n)} — {size(v)}" for i, (n, v) in enumerate(s["top"][:3], 1)))
    if "expiring" in blocks and s["expiring"]:
        parts.append("<b>Ближайшие сроки</b>\n" + "\n".join(
            f"{esc(n)} — до {time.strftime('%d.%m.%Y', time.localtime(t))}" for n, t in s["expiring"][:3]))
    if "server" in blocks:
        parts.append(f"<b>Сервер</b>\n<code>{esc(s['endpoint'])}</code> · порт {s['port']}\n"
                     f"Нагрузка: {info['load'][0]:.2f} из {info['cpus']}\n"
                     f"Память: {size(info['mem_used'])} из {size(info['mem_total'])}\n"
                     f"Диск: {size(info['disk_used'])} из {size(info['disk_total'])}"
                     + ("\n⚠️ Нужна перезагрузка" if info["reboot"] else ""))
    if "bot" in blocks and s.get("bot"):
        b = s["bot"]
        parts.append(f"<b>Бот</b>\nРаботает {duration(b['uptime'])} · админов: {b['admins']}\n"
                     f"Действий за 7 дней: {b['actions']}\nПоследний бэкап: {esc(b['backup_last'] or 'ещё не было')}")
    return head + "".join(f"\n\n<blockquote>{p}</blockquote>" for p in parts)
