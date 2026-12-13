"""Всё управление клиентами: им пользуются и бот, и мини-приложение."""
import asyncio
import math
import re
import time
from datetime import datetime, timedelta

from bot.core.helper import HelperError
from bot.core.ui import online

NAME_RE = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_-]{0,62}")
TERM_RE = re.compile(r"[1-9][0-9]{0,5}[hdw]")
MAX_DAYS = 36500
GB = 1024 ** 3


class Invalid(Exception):
    """Ошибка, текст которой можно показать пользователю."""


def day(ago: int = 0) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(time.time() - ago * 86400))


def month_start() -> str:
    return time.strftime("%Y-%m-01")


def term_until(date: str, now: float | None = None) -> str:
    """Дата «действует до» (включительно, по времени сервера) -> срок в часах."""
    try:
        end = datetime.strptime(str(date), "%Y-%m-%d") + timedelta(days=1)
        seconds = end.timestamp() - (now or time.time())
    except (ValueError, OverflowError):
        raise Invalid("Неверная дата") from None
    if not 0 < seconds <= MAX_DAYS * 86400:
        raise Invalid("Дата должна быть не в прошлом и не дальше 100 лет")
    return f"{math.ceil(seconds / 3600)}h"


def check_term(term) -> str:
    if not isinstance(term, str) or not TERM_RE.fullmatch(term):
        raise Invalid("Недопустимый срок")
    hours = int(term[:-1]) * {"h": 1, "d": 24, "w": 168}[term[-1]]
    if hours > MAX_DAYS * 24:
        raise Invalid("Срок не больше 100 лет. Для вечного доступа выберите «Навсегда»")
    return term


def check_name(name) -> str:
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise Invalid("Имя: латиница, цифры, _ и -, до 63 знаков, не начинается с -")
    return name


class Service:
    def __init__(self, helper, db):
        self.helper = helper
        self.db = db

    async def clients(self) -> list[dict]:
        listed, stats = await asyncio.gather(self.helper.query("list"), self.helper.query("stats"))
        stats = {s["name"]: s for s in stats}
        metas = self.db.metas()
        month, total = self.db.totals(month_start()), self.db.totals("0")
        out = []
        for c in listed:
            name, s = c["name"], stats.get(c["name"], {})
            meta = metas.get(name) or {"limit_bytes": 0, "blocked": "", "last_seen": 0}
            m, a = month.get(name, (0, 0, 0)), total.get(name, (0, 0, 0))
            out.append({
                "name": name, "ip": c.get("ip"), "expires_at": c.get("expires_at"),
                "online": online(s.get("last_handshake", 0)) and not meta["blocked"],
                "last_seen": max(s.get("last_handshake", 0), meta["last_seen"]),
                "month_rx": m[0], "month_tx": m[1], "month_online": m[2],
                "total_rx": a[0], "total_tx": a[1], "total_online": a[2],
                "limit_bytes": meta["limit_bytes"], "blocked": meta["blocked"]})
        return sorted(out, key=lambda c: c["name"].lower())

    async def client(self, name: str) -> dict:
        found = next((c for c in await self.clients() if c["name"] == check_name(name)), None)
        if not found:
            raise Invalid("Клиент не найден")
        return found

    def history(self, name: str | None = None, days: int = 30) -> list[dict]:
        data = self.db.history(day(days - 1), name)
        keys = [day(i) for i in range(days - 1, -1, -1)]
        return [dict(zip(("day", "rx", "tx", "online"), (k, *data.get(k, (0, 0, 0))))) for k in keys]

    async def _change(self, *args) -> dict:
        result = await self.helper.change(*args)
        items = result.get("results")
        failed = result.get("ok") is False or (items and items[0].get("status") in
                                                ("exists", "not_found", "invalid_name", "error"))
        if failed:
            status = (items or [{}])[0].get("status") or result.get("error") or "ошибка"
            raise Invalid({"exists": "Такое имя уже есть", "not_found": "Клиент не найден"}.get(status, str(status)))
        return result

    async def add(self, name: str, term: str | None = None, limit_gb: float = 0) -> None:
        check_name(name)
        if term:
            check_term(term)
        limit = self._limit(limit_gb)
        await self._change("add", name, *([term] if term else []))
        self.db.drop_client(name)  # история прежнего клиента с этим именем не наследуется
        self.db.set_meta(name, limit_bytes=limit)

    async def remove(self, name: str) -> None:
        await self._change("remove", check_name(name))
        self.db.drop_client(name)

    async def regen(self, name: str) -> None:
        await self._change("regen", check_name(name))

    async def rename(self, old: str, new: str) -> None:
        await self._change("rename", check_name(old), check_name(new))
        self.db.rename_client(old, new)

    async def expiry(self, name: str, mode: str, term: str | None = None) -> None:
        if mode == "clear":
            await self._change("expiry", check_name(name), "clear")
        elif mode in ("set", "extend"):
            await self._change("expiry", check_name(name), mode, check_term(term))
        else:
            raise Invalid("Недопустимый срок")

    async def block(self, name: str, blocked: bool, reason: str = "manual") -> None:
        await self._change("block" if blocked else "unblock", check_name(name))
        self.db.set_meta(name, blocked=reason if blocked else "")

    def _limit(self, limit_gb) -> int:
        try:
            value = float(limit_gb or 0)
        except (TypeError, ValueError):
            raise Invalid("Лимит должен быть числом") from None
        if not 0 <= value <= 1_000_000:
            raise Invalid("Недопустимый лимит")
        return int(value * GB)

    async def set_limit(self, name: str, limit_gb) -> None:
        check_name(name)
        await self.client(name)
        self.db.set_meta(name, limit_bytes=self._limit(limit_gb))
        await self.enforce_limits()

    async def collect(self, step: int = 60) -> None:
        listed, stats = await asyncio.gather(self.helper.query("list"), self.helper.query("stats"))
        listed, today = {c["name"] for c in listed}, day()
        with self.db.batch():
            for s in stats:
                if s["name"] in listed:
                    last = s.get("last_handshake", 0)
                    self.db.sample(s["name"], s.get("rx", 0), s.get("tx", 0), online(last), last, today, step)

    async def enforce_limits(self) -> list[tuple[str, bool]]:
        """Отключает превысивших месячный лимит и возвращает тех, у кого он снова не превышен."""
        used, metas = self.db.totals(month_start()), self.db.metas()
        changes = []
        for c in await self.helper.query("list"):
            name = c["name"]
            meta = metas.get(name) or {"limit_bytes": 0, "blocked": ""}
            rx, tx, _ = used.get(name, (0, 0, 0))
            over = bool(meta["limit_bytes"]) and rx + tx >= meta["limit_bytes"]
            try:
                if over and not meta["blocked"]:
                    await self.block(name, True, "limit")
                    changes.append((name, True))
                elif not over and meta["blocked"] == "limit":
                    await self.block(name, False)
                    changes.append((name, False))
            except (Invalid, HelperError):
                continue
        return changes
