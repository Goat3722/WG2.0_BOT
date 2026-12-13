import base64
import time

from aiogram.types import BufferedInputFile

from bot.core.package import installer


async def send_backup(bot, config, helper) -> None:
    data = await helper.change("backup")
    await bot.send_document(
        config.owner_id,
        BufferedInputFile(base64.b64decode(data["data"]), filename=data["name"]),
        caption="Полный бэкап под паролем. Перенос на новый сервер: скопируйте файл туда "
                f"и выполните <code>bash {data['name']}</code>")


async def send_installer(bot, chat_id: int) -> None:
    name = time.strftime("vpn-bot-install-%Y-%m-%d.sh")
    await bot.send_document(
        chat_id, BufferedInputFile(installer(), filename=name),
        caption="Установщик для друга: без ваших ключей, клиентов и токена. "
                f"На чистой Ubuntu 24.04: <code>bash {name}</code>")
