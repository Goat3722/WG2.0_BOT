"""Сообщения владельцу и админам по инициативе бота."""
import logging

from aiogram.exceptions import TelegramAPIError

log = logging.getLogger("awg-bot")


async def notify(bot, config, db, text: str) -> bool:
    """True, если владелец сообщение получил."""
    delivered = False
    for uid in [config.owner_id, *db.admins()]:
        try:
            await bot.send_message(uid, text)
            delivered = delivered or uid == config.owner_id
        except TelegramAPIError as exc:
            log.warning("Уведомление не доставлено: %s", type(exc).__name__)
    return delivered
