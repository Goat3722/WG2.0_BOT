"""Маршруты для роутера из открытых каталогов.

Основной — impDomain (публичный API), дополняет его iplist.opencck.org (rekryt/iplist, MIT).
Несколько сервисов, которых нет ни там ни там, читаются со страниц NexNode.
"""
import asyncio
import io
import ipaddress
import json
import re
import socket
import time
import zipfile
from urllib.parse import quote, urlencode

import aiohttp

from bot.core.service import Invalid

SOURCE = "https://iplist.opencck.org/"
IMP = "https://impdomain.com/api/v1/"
NEX = "https://nexnode.org/routes/"
# Порядок здесь — порядок категорий на экране. «РФ · …» обычно пускают напрямую, мимо VPN
CATEGORIES = {
    "it-kompanii-i-ai": "Нейросети и IT", "media-platformy": "Видео и музыка",
    "sotsialnye-seti-i-messendzhery": "Соцсети и мессенджеры", "igry-i-igrovye-platformy": "Игры",
    "servisy-i-instrumenty": "Сервисы и инструменты", "novosti-i-smi": "Новости",
    "anime-i-manga": "Аниме и манга", "knigi-znaniya-i-tvorchestvo": "Книги и творчество",
    "internet-magaziny-i-torgovye-platformy": "Магазины", "finansy-i-kripto": "Финансы",
    "torrenty": "Торренты", "dlya-vzroslyh": "18+", "prochee": "Прочее",
    "marketpleysy": "РФ · Маркетплейсы", "finansovye-i-bankovskie-uslugi": "РФ · Банки",
    "gosudarstvennye-i-munitsipalnye-resursy": "РФ · Госресурсы",
    "razvlecheniya-kino-i-tv": "РФ · Кино и ТВ", "sotsseti-i-forumy": "РФ · Соцсети и форумы",
    "internet-i-tehnologii": "РФ · Интернет и технологии", "operatory-svyazi": "РФ · Операторы связи",
    "obrazovanie": "РФ · Образование", "zdorove": "РФ · Здоровье",
}
# Категории iplist -> наши
IPLIST = {
    "ai": "it-kompanii-i-ai", "jetbrains": "it-kompanii-i-ai", "hosting": "it-kompanii-i-ai",
    "youtube": "media-platformy", "video": "media-platformy", "music": "media-platformy",
    "socials": "sotsialnye-seti-i-messendzhery", "messengers": "sotsialnye-seti-i-messendzhery",
    "discord": "sotsialnye-seti-i-messendzhery", "games": "igry-i-igrovye-platformy",
    "tools": "servisy-i-instrumenty", "news": "novosti-i-smi", "anime": "anime-i-manga",
    "education": "knigi-znaniya-i-tvorchestvo", "art": "knigi-znaniya-i-tvorchestvo",
    "shop": "internet-magaziny-i-torgovye-platformy", "finance": "finansy-i-kripto",
    "torrent": "torrenty", "porn": "dlya-vzroslyh", "casino": "prochee",
}
# Есть только на NexNode: {страница: (название, категория)}
EXTRA = {
    "lovable": ("Lovable", "it-kompanii-i-ai"), "lg-thinq": ("LG ThinQ", "it-kompanii-i-ai"),
    "efootball": ("eFootball", "igry-i-igrovye-platformy"),
    "demonware-limited": ("Demonware (Call of Duty)", "igry-i-igrovye-platformy"),
    "world-of-warplanes": ("World of Warplanes", "igry-i-igrovye-platformy"),
    "videocdn-tv": ("VideoCDN", "media-platformy"), "tevas": ("Tevas", "prochee"),
    "ru-tricolor-tv": ("Триколор", "razvlecheniya-kino-i-tv"),
    "ru-mosobleirts-rf": ("МосОблЕИРЦ", "gosudarstvennye-i-munitsipalnye-resursy"),
    "ru-skbkontur": ("СКБ Контур", "internet-i-tehnologii"),
}
# Один и тот же сервис под разными адресами: при наличии первого второй не нужен
SAME = {"x.com": "twitter.com", "copilot": "copilot.microsoft.com", "ui.com": "ubiquiti.com"}
MAX_SITES = 150
MAX_LINES = 1000  # длиннее роутер может не принять, файл делится на части
MODES = {"nets": "cidr4", "ips": "ip4"}
FRESH = 6 * 3600


def direct(category: str) -> bool:
    """Российские сервисы: их маршруты ведут через провайдера, а не через VPN."""
    return CATEGORIES.get(category, "").startswith("РФ")


class Routes:
    def __init__(self, exclude: str = ""):
        self.cache: dict = {}
        self.exclude = exclude  # IP VPN-сервера не должен попасть в маршруты через сам VPN

    async def _fetch(self, url: str) -> bytes:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
                async with session.get(url) as response:
                    response.raise_for_status()
                    return await response.read()
        except (aiohttp.ClientError, TimeoutError):
            raise Invalid("Источник списков сейчас недоступен, попробуйте позже") from None

    async def _json(self, url: str) -> dict:
        try:
            data = json.loads(await self._fetch(url))
            if not isinstance(data, dict):
                raise ValueError
        except ValueError:
            raise Invalid("Источник списков сейчас недоступен, попробуйте позже") from None
        return data

    async def _get(self, params: list) -> dict:
        return await self._json(SOURCE + "?" + urlencode([("format", "json"), *params]))

    async def _imp_list(self) -> dict:
        found = {}
        for item in (await self._json(IMP + "services?limit=1000")).get("items", []):
            found[str(item["slug"])] = (str(item.get("name") or item["slug"]), str(item.get("category")), "imp")
        return found

    async def _iplist_list(self) -> dict:
        return {site: (site, IPLIST.get(group, "prochee"), "iplist")
                for site, group in (await self._get([("data", "group")])).items()}

    async def services(self) -> dict:
        """{сервис: (название, категория, источник)}, обновляется раз в 6 часов."""
        hit = self.cache.get("services")
        if hit and time.time() < hit[0]:
            return hit[1]
        imp, iplist = await asyncio.gather(self._imp_list(), self._iplist_list(), return_exceptions=True)
        lists = [x for x in (iplist, imp) if isinstance(x, dict) and x]  # impDomain последним: он главнее
        if not lists:
            raise Invalid("Источник списков сейчас недоступен, попробуйте позже")
        found = {site: (name, category, "nex") for site, (name, category) in EXTRA.items()}
        for part in lists:
            found.update(part)
        for twin, main in SAME.items():
            if main in found:
                found.pop(twin, None)
        full = len(lists) == 2
        if not full and hit and len(hit[1]) > len(found):
            found = hit[1]  # прежний полный список лучше нового обрезанного
        self.cache["services"] = (time.time() + (FRESH if full else 600), found)
        return found

    async def catalog(self) -> list[dict]:
        known = await self.services()
        labels = names_of(known)
        groups: dict = {}
        for site in sorted(known, key=lambda s: labels[s].lower()):
            groups.setdefault(known[site][1], []).append(site)
        order = list(CATEGORIES)
        return [{"id": g, "title": CATEGORIES.get(g, g), "direct": direct(g), "sites": groups[g],
                 "names": {s: labels[s] for s in groups[g] if labels[s] != s}}
                for g in sorted(groups, key=lambda g: order.index(g) if g in order else len(order))]

    async def check(self, sites) -> dict:
        """Оставляет только известные сервисы и возвращает {сервис: (название, категория, источник)}."""
        known = await self.services()
        if not isinstance(sites, list) or not sites or not all(isinstance(s, str) and s in known for s in sites):
            raise Invalid("Выберите сервисы из списка")
        if len(sites) > MAX_SITES:
            raise Invalid(f"Не больше {MAX_SITES} сервисов за раз")
        return {s: known[s] for s in sorted(set(sites))}

    async def _imp_data(self, site: str, kind: str) -> list:
        url = f"{IMP}services/{quote(site, safe='')}/data/"
        lines = str((await self._json(url + kind)).get("content") or "").split()
        if not lines and kind == "ip4":  # точных адресов нет — берём подсети
            lines = str((await self._json(url + "cidr4")).get("content") or "").split()
        return lines

    async def _nex_data(self, site: str, kind: str) -> list:
        if kind == "domains":
            return []
        page = (await self._fetch(NEX + quote(site, safe=""))).decode("utf-8", "replace")
        found = re.findall(r"route add ([\d.]+) mask ([\d.]+)", page, re.IGNORECASE)
        return sorted({f"{address}/{mask}" for address, mask in found})

    async def data(self, kind: str, sites) -> dict:
        """Кэш по одному сервису: скачивается только недостающее, память не растёт с числом наборов."""
        known = await self.services()
        now = time.time()
        missing = [s for s in sites if now - self.cache.get((kind, s), (0,))[0] >= FRESH]
        if bulk := [s for s in missing if known[s][2] == "iplist"]:
            got = await self._get([("data", kind), *[("site", s) for s in bulk]])
            for site in bulk:
                self.cache[kind, site] = (now, got.get(site, []))
        limit = asyncio.Semaphore(6)  # не заваливать источник сотней запросов сразу

        async def one(site):
            read = self._imp_data if known[site][2] == "imp" else self._nex_data
            async with limit:
                self.cache[kind, site] = (now, await read(site, kind))

        await asyncio.gather(*[one(s) for s in missing if known[s][2] != "iplist"])
        return {s: self.cache[kind, s][1] for s in sites}

    def networks(self, values) -> list:
        skip = ipaddress.ip_address(self.exclude) if self.exclude else None
        nets = []
        for value in values:
            try:
                net = ipaddress.IPv4Network(str(value).strip(), strict=False)
            except ValueError:
                continue
            if net.is_global and net.prefixlen >= 8 and not (skip and skip in net):
                nets.append(net)
        return list(ipaddress.collapse_addresses(nets))

    async def build(self, sites, kind: str, mode: str = "nets") -> tuple[list[tuple[str, bytes]], str]:
        """([(имя файла, содержимое)], подпись). kind: bat, domains или zip.

        Файл называется по сервису, а если из категории выбрано несколько — по категории.
        """
        if kind not in ("bat", "domains", "zip") or mode not in MODES:
            raise Invalid("Неизвестный формат")
        picked = await self.check(sites)
        labels = names_of(await self.services())
        groups: dict = {}
        for site, (_, group, _) in picked.items():
            groups.setdefault(group, []).append(site)
        ips = await self.data(MODES[mode], list(picked)) if kind != "domains" else {}
        hosts = await self.data("domains", list(picked)) if kind != "bat" else {}
        titles = {g: file_name(labels[members[0]] if len(members) == 1 else CATEGORIES.get(g, g))
                  for g, members in groups.items()}

        def nets_of(members):
            return self.networks(v for s in members for v in ips.get(s, []))

        def domains_of(members):
            # У части сервисов списка доменов нет — тогда сам адрес сайта
            found = {d for s in members for d in domains(hosts.get(s) or ([s] if "." in s else []))}
            return "\n".join(sorted(found)).encode()

        def routed(names):
            """Подсказка, какие файлы вести мимо VPN."""
            return f". Напрямую, через провайдера, а не VPN: {', '.join(names)}" if names else ""

        if kind == "domains":
            files = [(f"{titles[g]}-domains.txt", text) for g, m in groups.items() if (text := domains_of(m))]
            if not files:
                raise Invalid("Для выбранного нет списка доменов")
            skip = [n for n, g in zip([f"{titles[g]}-domains.txt" for g in groups], groups) if direct(g)]
            return files, f"Сервисов: {len(picked)}{routed(skip)}"
        if kind == "bat":
            files, skip, total = [], [], 0
            for group, members in groups.items():
                if nets := nets_of(members):
                    parts = bat_files(titles[group], nets)
                    files += parts
                    total += len(nets)
                    skip += [name for name, _ in parts] if direct(group) else []
            if not files:
                raise Invalid("Для выбранного нет адресов")
            many = ". Файлов несколько — загрузите в роутер все по очереди" if len(files) > len(groups) else ""
            return files, f"Маршрутов: {total}{many}{routed(skip)}"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
            for group, members in groups.items():
                folder = file_name(CATEGORIES.get(group, group))
                for site in members:
                    name = file_name(labels[site])
                    for part, content in bat_files(name, nets_of([site])):
                        archive.writestr(f"{folder}/{part}", content)
                    if text := domains_of([site]):
                        archive.writestr(f"{folder}/{name}-domains.txt", text)
                if len(members) > 1:
                    for part, content in bat_files(folder, nets_of(members)):
                        archive.writestr(f"{folder}/{part}", content)
        name = next(iter(titles.values())) if len(titles) == 1 else "VPN-маршруты"
        skip = [file_name(CATEGORIES.get(g, g)) for g in groups if direct(g)]
        return [(f"{name}.zip", buf.getvalue())], f"Папки по категориям, сервисов: {len(picked)}{routed(skip)}"


def names_of(known: dict) -> dict:
    """{сервис: подпись}. Одинаковые названия различаются адресом."""
    count: dict = {}
    for name, _, _ in known.values():
        count[name.lower()] = count.get(name.lower(), 0) + 1
    return {site: name if count[name.lower()] == 1 else site for site, (name, _, _) in known.items()}


def bat_files(title: str, nets: list) -> list[tuple[str, bytes]]:
    chunks = [nets[i:i + MAX_LINES] for i in range(0, len(nets), MAX_LINES)]
    return [(f"{title}.bat" if len(chunks) == 1 else f"{title}-{n}.bat", bat(chunk))
            for n, chunk in enumerate(chunks, 1)]


def file_name(text: str) -> str:
    """Имя приходит из чужого списка: без путей и служебных знаков."""
    clean = "".join(c for c in str(text) if c.isalnum() or c in " .-_+@").strip(" .")
    return clean[:80] or "routes"


def server_ip() -> str:
    """Адрес, с которого сервер ходит в интернет; пакеты не отправляются."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("1.1.1.1", 53))
            return sock.getsockname()[0]
        except OSError:
            return ""


def domains(values) -> list[str]:
    return [d for d in (str(v).strip().lower() for v in values)
            if d and len(d) < 254 and all(c.isalnum() or c in ".-_*" for c in d)]


def bat(nets) -> bytes:
    """Формат, который Keenetic/Netcraze принимают в «Маршрутизация → Загрузить из файла»."""
    return "".join(f"route add {n.network_address} mask {n.netmask} 0.0.0.0\r\n" for n in nets).encode()
