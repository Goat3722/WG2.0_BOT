"""Номер версии, проверка новых релизов на GitHub и ход обновления."""
import json
import re
import time
from pathlib import Path

import aiohttp

from bot.core.service import Invalid

ROOT = Path(__file__).resolve().parents[2]
RELEASE_API = "https://api.github.com/repos/Goat3722/WG2.0_BOT/releases/latest"
STATUS = Path("/run/awg-bot-update.json")  # пишет update.sh
# читается один раз: это версия запущенного кода, а не того, что лежит на диске
CURRENT = (ROOT / "VERSION").read_text().strip() if (ROOT / "VERSION").exists() else "0.0.0"
cache: dict = {}


def number(version: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", version)[:3])


async def _fetch() -> dict:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
        async with session.get(RELEASE_API, headers={"User-Agent": "awg-bot"}) as response:
            response.raise_for_status()
            return await response.json()


async def latest() -> dict:
    """{current, latest, available, notes}. Ответ GitHub помнится пять минут: у него есть лимит запросов."""
    if time.time() - cache.get("at", 0) >= 300:
        try:
            data = await _fetch()
            tag = str(data["tag_name"])
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError):
            raise Invalid("GitHub не отвечает, попробуйте позже") from None
        cache.update(at=time.time(), latest=tag.removeprefix("v"), notes=str(data.get("body") or "")[:3000])
    return {"current": CURRENT, "latest": cache["latest"], "notes": cache["notes"],
            "available": number(cache["latest"]) > number(CURRENT)}


def status() -> dict | None:
    try:
        return json.loads(STATUS.read_text())
    except (OSError, ValueError):
        return None
