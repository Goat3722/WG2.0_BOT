"""Проверка отправителя на каждом сообщении и нажатии. Только личные чаты."""
from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message


class Access(BaseMiddleware):
    def __init__(self, owner_id: int, db):
        self.owner_id = owner_id
        self.db = db

    async def __call__(self, handler, event, data):
        user = event.from_user
        message = event.message if isinstance(event, CallbackQuery) else event
        if user is None or message is None or message.chat.type != "private":
            return None
        if user.id == self.owner_id:
            role = "owner"
        elif user.id in self.db.admins():
            role = "admin"
        else:
            if isinstance(event, Message) and (event.text or "").split()[:1] == ["/start"]:
                await event.answer(f"Нет доступа. Ваш ID: <code>{user.id}</code>")
            return None
        data["role"] = role
        return await handler(event, data)
