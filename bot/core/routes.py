"""Маршруты для роутера из открытого списка iplist.opencck.org (rekryt/iplist, MIT)."""
import io
import ipaddress
import json
import time
import zipfile
from urllib.parse import urlencode

import aiohttp

from bot.core.service import Invalid

SOURCE = "https://iplist.opencck.org/"
CATEGORIES = {
    "ai": "🤖 Нейросети", "youtube": "▶️ YouTube", "video": "🎬 Видео", "socials": "📱 Соцсети",
    "messengers": "💬 Мессенджеры", "discord": "🎧 Discord", "music": "🎵 Музыка", "games": "🎮 Игры",
    "tools": "🛠 Инструменты", "jetbrains": "🧩 JetBrains", "hosting": "🗄 Хостинги", "news": "📰 Новости",
    "education": "🎓 Учёба", "art": "🎨 Творчество", "anime": "🌸 Аниме", "shop": "🛒 Магазины",
    "finance": "💳 Финансы", "torrent": "🧲 Торренты", "casino": "🎰 Казино", "porn": "🔞 18+",
}
MAX_SITES = 60
MODES = {"nets": "cidr4", "ips": "ip4"}


class Routes:
    def __init__(self, exclude: str = ""):
        self.cache: dict = {}
        self.exclude = exclude  # IP VPN-сервера не должен попасть в маршруты через сам VPN

    async def _get(self, params: list) -> dict:
        url = SOURCE + "?" + urlencode([("format", "json"), *params])
        hit = self.cache.get(url)
        if hit and time.time() - hit[0] < 6 * 3600:
            return hit[1]
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
                async with session.get(url) as response:
                    response.raise_for_status()
                    data = json.loads(await response.read())
            if not isinstance(data, dict):
                raise ValueError
        except (aiohttp.ClientError, TimeoutError, ValueError):
            raise Invalid("Источник списков сейчас недоступен, попробуйте позже") from None
        self.cache[url] = (time.time(), data)
        return data

    async def catalog(self) -> list[dict]:
        groups: dict = {}
        for site, group in sorted((await self._get([("data", "group")])).items()):
            groups.setdefault(group, []).append(site)
        order = list(CATEGORIES)
        return [{"id": g, "title": CATEGORIES.get(g, g), "sites": groups[g]}
                for g in sorted(groups, key=lambda g: order.index(g) if g in order else len(order))]

    async def check(self, sites) -> dict:
        """Оставляет только известные сервисы и возвращает {сайт: категория}."""
        known = await self._get([("data", "group")])
        if not isinstance(sites, list) or not sites or not all(isinstance(s, str) and s in known for s in sites):
            raise Invalid("Выберите сервисы из списка")
        if len(sites) > MAX_SITES:
            raise Invalid(f"Не больше {MAX_SITES} сервисов за раз")
        return {s: known[s] for s in sorted(set(sites))}

    async def data(self, kind: str, sites) -> dict:
        return await self._get([("data", kind), *[("site", s) for s in sites]])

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

    async def build(self, sites, kind: str, mode: str = "nets") -> tuple[str, bytes, str]:
        """(имя файла, содержимое, подпись). kind: bat, domains или zip."""
        if kind not in ("bat", "domains", "zip") or mode not in MODES:
            raise Invalid("Неизвестный формат")
        picked = await self.check(sites)
        stamp = time.strftime("%Y-%m-%d")
        ips = await self.data(MODES[mode], picked) if kind != "domains" else {}
        names = await self.data("domains", picked) if kind != "bat" else {}
        if kind == "bat":
            nets = self.networks(v for s in picked for v in ips.get(s, []))
            if not nets:
                raise Invalid("Для выбранного нет адресов")
            warning = ". Это много: роутер может не принять файл, выберите меньше сервисов или «Подсети»" if len(nets) > 1000 else ""
            return f"routes-{stamp}.bat", bat(nets), f"Маршрутов: {len(nets)}, сервисов: {len(picked)}{warning}"
        if kind == "domains":
            found = sorted({d for s in picked for d in domains(names.get(s, []))})
            return f"domains-{stamp}.txt", "\n".join(found).encode(), f"Доменов: {len(found)}"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
            for site, group in picked.items():
                nets = self.networks(ips.get(site, []))
                if nets:
                    archive.writestr(f"{group}/{site}.bat", bat(nets))
                archive.writestr(f"{group}/{site}.domains.txt", "\n".join(domains(names.get(site, []))))
        return f"routes-{stamp}.zip", buf.getvalue(), f"Папки по категориям, сервисов: {len(picked)}"


def domains(values) -> list[str]:
    return [d for d in (str(v).strip().lower() for v in values)
            if d and len(d) < 254 and all(c.isalnum() or c in ".-_*" for c in d)]


def bat(nets) -> bytes:
    """Формат, который Keenetic/Netcraze принимают в «Маршрутизация → Загрузить из файла»."""
    return "".join(f"route add {n.network_address} mask {n.netmask} 0.0.0.0\r\n" for n in nets).encode()
