"""Кнопка меню: с доменом ведёт в панель, без домена сбрасывается."""
import asyncio

from bot.core.config import Config
from bot.modules import webapp


class FakeBot:
    def __init__(self):
        self.buttons = {}

    async def set_chat_menu_button(self, chat_id, menu_button):
        self.buttons[chat_id] = menu_button


class FakeDB:
    def admins(self):
        return [200]


def test_stale_button_is_reset_without_domain():
    bot = FakeBot()
    config = Config(token="1:x", owner_id=100, db_path="", config_ttl=60)
    asyncio.run(webapp.background(bot, config, FakeDB(), None))
    assert {uid: b.type for uid, b in bot.buttons.items()} == {100: "default", 200: "default"}


def test_button_opens_panel_with_domain():
    bot = FakeBot()
    config = Config(token="1:x", owner_id=100, db_path="", config_ttl=60, domain="vpn.example.com")
    asyncio.run(webapp.set_buttons(bot, config, FakeDB()))
    assert bot.buttons[100].web_app.url == "https://vpn.example.com/"


def test_installer_and_backup_carry_the_same_files():
    from bot.core.package import PARTS
    from tests.test_helper import helper
    assert PARTS == helper.CODE_PARTS and "domain.sh" in PARTS
