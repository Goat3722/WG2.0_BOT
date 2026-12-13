"""Маршруты для роутера из открытого списка iplist.opencck.org (rekryt/iplist, MIT)."""
import io
import ipaddress
import json
import socket
import time
import zipfile
from urllib.parse import urlencode

import aiohttp

from bot.core.service import Invalid

SOURCE = "https://iplist.opencck.org/"
CATEGORIES = {
    "ai": "Нейросети", "youtube": "YouTube", "video": "Видео", "socials": "Соцсети",
    "messengers": "Мессенджеры", "discord": "Discord", "music": "Музыка", "games": "Игры",
    "tools": "Инструменты", "jetbrains": "JetBrains", "hosting": "Хостинги", "news": "Новости",
    "education": "Учёба", "art": "Творчество", "anime": "Аниме", "shop": "Магазины",
    "finance": "Финансы", "torrent": "Торренты", "casino": "Казино", "porn": "18+",
}
MAX_SITES = 100
MODES = {"nets": "cidr4", "ips": "ip4"}


class Routes:
    def __init__(self, exclude: str = ""):
        self.cache: dict = {}
        self.exclude = exclude  # IP VPN-сервера не должен попасть в маршруты через сам VPN

    async def _get(self, params: list) -> dict:
        url = SOURCE + "?" + urlencode([("format", "json"), *params])
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
                async with session.get(url) as response:
                    response.raise_for_status()
                    data = json.loads(await response.read())
            if not isinstance(data, dict):
                raise ValueError
        except (aiohttp.ClientError, TimeoutError, ValueError):
            raise Invalid("Источник списков сейчас недоступен, попробуйте позже") from None
        return data

    async def known(self) -> dict:
        """{сервис: категория}, обновляется раз в 6 часов."""
        hit = self.cache.get("groups")
        if not hit or time.time() - hit[0] >= 6 * 3600:
            hit = self.cache["groups"] = (time.time(), await self._get([("data", "group")]))
        return hit[1]

    async def catalog(self) -> list[dict]:
        groups: dict = {}
        for site, group in sorted((await self.known()).items()):
            groups.setdefault(group, []).append(site)
        order = list(CATEGORIES)
        return [{"id": g, "title": CATEGORIES.get(g, g), "sites": groups[g]}
                for g in sorted(groups, key=lambda g: order.index(g) if g in order else len(order))]

    async def check(self, sites) -> dict:
        """Оставляет только известные сервисы и возвращает {сайт: категория}."""
        known = await self.known()
        if not isinstance(sites, list) or not sites or not all(isinstance(s, str) and s in known for s in sites):
            raise Invalid("Выберите сервисы из списка")
        if len(sites) > MAX_SITES:
            raise Invalid(f"Не больше {MAX_SITES} сервисов за раз")
        return {s: known[s] for s in sorted(set(sites))}

    async def data(self, kind: str, sites) -> dict:
        """Кэш по одному сервису: скачивается только недостающее, память не растёт с числом наборов."""
        now = time.time()
        missing = [s for s in sites if now - self.cache.get((kind, s), (0,))[0] >= 6 * 3600]
        if missing:
            got = await self._get([("data", kind), *[("site", s) for s in missing]])
            for site in missing:
                self.cache[kind, site] = (now, got.get(site, []))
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
        groups: dict = {}
        for site, group in (await self.check(sites)).items():
            groups.setdefault(group, []).append(site)
        picked = [s for members in groups.values() for s in members]
        ips = await self.data(MODES[mode], picked) if kind != "domains" else {}
        names = await self.data("domains", picked) if kind != "bat" else {}
        titles = {g: file_name(members[0] if len(members) == 1 else CATEGORIES.get(g, g))
                  for g, members in groups.items()}

        def nets_of(members):
            return self.networks(v for s in members for v in ips.get(s, []))

        def domains_of(members):
            return "\n".join(sorted({d for s in members for d in domains(names.get(s, []))})).encode()

        if kind == "domains":
            return ([(f"{titles[g]}-domains.txt", domains_of(m)) for g, m in groups.items()],
                    f"Сервисов: {len(picked)}")
        if kind == "bat":
            files, total, largest = [], 0, 0
            for group, members in groups.items():
                nets = nets_of(members)
                if nets:
                    files.append((f"{titles[group]}.bat", bat(nets)))
                    total, largest = total + len(nets), max(largest, len(nets))
            if not files:
                raise Invalid("Для выбранного нет адресов")
            warning = (". В файле больше 1000 строк: роутер может его не принять, выберите меньше сервисов"
                       if largest > 1000 else "")
            return files, f"Маршрутов: {total}{warning}"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
            for group, members in groups.items():
                folder = file_name(CATEGORIES.get(group, group))
                for site in members:
                    if nets := nets_of([site]):
                        archive.writestr(f"{folder}/{file_name(site)}.bat", bat(nets))
                    archive.writestr(f"{folder}/{file_name(site)}-domains.txt", domains_of([site]))
                if len(members) > 1 and (nets := nets_of(members)):
                    archive.writestr(f"{folder}/{folder}.bat", bat(nets))
        name = next(iter(titles.values())) if len(titles) == 1 else "VPN-маршруты"
        return [(f"{name}.zip", buf.getvalue())], f"Папки по категориям, сервисов: {len(picked)}"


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
