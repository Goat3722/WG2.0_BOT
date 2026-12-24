"""Сроки с датой, маршруты и цвета кнопок."""
import asyncio
import io
import time
import zipfile

import pytest

from bot.core import dashboard
from bot.core.routes import Routes, file_name
from bot.core.service import Invalid, check_term, term_until
from bot.core.ui import kb
from tests.test_full import OWNER, web
from tests.test_helper import helper


def test_terms():
    now = time.mktime(time.strptime("2027-03-10 12:00", "%Y-%m-%d %H:%M"))
    assert term_until("2027-03-10", now) == "12h"
    assert term_until("2027-03-20", now) in ("252h", "251h", "253h")  # переход на летнее время
    for bad in ("2027-03-09", "2200-01-01", "завтра", "", "2027-13-01"):
        with pytest.raises(Invalid):
            term_until(bad, now)
    assert check_term("45d") == "45d"
    for bad in ("0d", "10y", "99999w", "1d; id", None):
        with pytest.raises(Invalid):
            check_term(bad)
    assert helper.build(["add", "a", "1234h"])[0][2] == "--expires=1234h"
    with pytest.raises(helper.Refused):
        helper.build(["add", "a", "0h"])


class FakeRoutes(Routes):
    async def _imp_list(self):
        return {}

    async def services(self):
        found = await super().services()
        return {s: v for s, v in found.items() if v[2] != "nex"}

    async def _get(self, params):
        kind = params[0][1]
        if kind == "group":
            return {"a.com": "ai", "b.com": "ai", "y.com": "youtube"}
        sites = [v for _, v in params[1:]]
        if kind == "domains":
            return {s: [s, "cdn." + s, "bad name\n"] for s in sites}
        return {s: ["8.8.0.0/24", "8.8.1.0/24", "10.0.0.0/8", "0.0.0.0/0", "93.184.0.0/16", "junk"] for s in sites}


def test_routes_files():
    routes = FakeRoutes("93.184.216.34")
    build = lambda sites, kind: asyncio.run(routes.build(sites, kind))[0]
    # один сервис — файл с его названием
    [(name, data)] = build(["a.com"], "bat")
    # соседние сети склеены; частные, нулевой маршрут и сеть с адресом сервера выброшены
    assert name == "a.com.bat" and data == b"route add 8.8.0.0 mask 255.255.254.0 0.0.0.0\r\n"
    assert build(["a.com"], "domains") == [("a.com-domains.txt", b"a.com\ncdn.a.com")]
    # несколько из категории — название категории; разные категории — разные файлы
    assert [n for n, _ in build(["a.com", "b.com"], "bat")] == ["Нейросети и IT.bat"]
    assert [n for n, _ in build(["a.com", "y.com"], "bat")] == ["a.com.bat", "y.com.bat"]
    [(name, data)] = build(["a.com", "b.com"], "zip")
    assert name == "Нейросети и IT.zip"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert {"Нейросети и IT/a.com.bat", "Нейросети и IT/Нейросети и IT.bat", "Нейросети и IT/b.com-domains.txt"} <= set(z.namelist())
    assert build(["a.com", "y.com"], "zip")[0][0] == "VPN-маршруты.zip"
    assert file_name("../../e\nvil") == "evil"
    for sites, kind in (([], "bat"), (["evil.com"], "bat"), ("a.com", "bat"), (["a.com"], "exe")):
        with pytest.raises(Invalid):
            build(sites, kind)


class TwoSources(FakeRoutes):
    async def _imp_list(self):
        return {"a.com": ("A Service", "marketpleysy", "imp"), "big.com": ("Big", "prochee", "imp")}

    async def _json(self, url):
        if url.endswith("domains"):
            return {"content": ""}
        nets = [f"11.{i // 250}.{i % 250}.1/32" for i in range(1500)] if "big.com" in url else ["9.9.9.0/24"]
        return {"content": "\n".join(nets)}


def test_two_sources():
    routes = TwoSources()
    known = asyncio.run(routes.services())
    assert known["a.com"][2] == "imp" and known["b.com"][2] == "iplist"  # impDomain главнее
    # длинный список делится, файл без названия не остаётся без адресов
    files, _ = asyncio.run(routes.build(["big.com"], "bat"))
    assert [n for n, _ in files] == ["Big-1.bat", "Big-2.bat"]
    assert [c.count(b"\r\n") for _, c in files] == [1000, 500]
    # российские файлы помечены: их ведут мимо VPN
    files, caption = asyncio.run(routes.build(["a.com", "b.com"], "bat"))
    assert "Напрямую" in caption and caption.endswith("A Service.bat") and len(files) == 2
    assert asyncio.run(routes.build(["a.com"], "domains"))[0] == [("A Service-domains.txt", b"a.com")]


def test_button_colors():
    row = kb([("x", "rm!:1"), ("y", "add"), ("z", "cl:0"), ("m", "menu")]).inline_keyboard[0]
    assert [b.style for b in row] == ["danger", "success", "primary", None]


def test_web_until_and_routes(tmp_path):
    async def scenario(client, login, env):
        from bot.web.server import CTX
        client.app[CTX]["routes"] = FakeRoutes()
        owner = await login(OWNER)
        res = await client.post("/api/clients", json={"name": "d", "until": "2099-01-01"}, headers=owner)
        assert res.status == 200 and env.helper.calls[-1][2].endswith("h")
        catalog = await (await client.get("/api/routes", headers=owner)).json()
        assert [g["id"] for g in catalog] == ["it-kompanii-i-ai", "media-platformy"]
        env.session.calls.clear()
        res = await client.post("/api/routes/send", json={"sites": ["a.com"], "format": "bat"}, headers=owner)
        assert res.status == 200 and env.session.calls[0].chat_id == OWNER
        assert (await client.get("/api/routes")).status == 401
        assert (await (await client.get("/api/dns", headers=owner)).json())["dot"][0]["host"] == "dns.google"
        assert (await client.get("/api/dns")).status == 401
    web(tmp_path, scenario)


def test_home_screen_and_look(tmp_path):
    async def scenario(client, login, env):
        owner = await login(OWNER)
        res = await client.post("/api/settings/look", json={"title": "  Мой <VPN> ", "note": "для семьи",
                                                            "blocks": ["clients", "bot"]}, headers=owner)
        assert res.status == 200
        s = await (await client.get("/api/overview", headers=owner)).json()
        assert s["title"] == "Мой <VPN>" and s["blocks"] == ["clients", "bot"] and s["bot"]["admins"] >= 0
        text = dashboard.text(s)
        assert "Мой &lt;VPN&gt;" in text and "<b>Бот</b>" in text and "<b>Сервер</b>" not in text
        for bad in ({"title": "x" * 41}, {"blocks": ["nope"]}, {"note": 5}):
            assert (await client.post("/api/settings/look", json=bad, headers=owner)).status == 400
        await client.post("/api/settings/look", json={"title": ""}, headers=owner)
        assert (await (await client.get("/api/settings", headers=owner)).json())["title"] == "Управление VPN"
    web(tmp_path, scenario)


def test_bot_screens(tmp_path, monkeypatch):
    from bot.modules import routes as routes_module
    from tests.test_bot import Env

    env = Env(tmp_path)
    monkeypatch.setattr(routes_module, "routes", FakeRoutes())
    env.send(OWNER, "/start")
    assert "Управление VPN" in env.texts() and "Последний бэкап" in env.texts()
    for data in ("stat", "look", "look:t:server", "rt", "dns"):
        env.press(OWNER, data)
    assert "dns.google" in env.texts()
    assert "server" not in dashboard.prefs(env.db)["blocks"]
    env.press(OWNER, "look:title")
    env.send(OWNER, "Дом")
    assert dashboard.prefs(env.db)["title"] == "Дом"
    sent = [c.document.filename for c in env.press(OWNER, "rta:it-kompanii-i-ai") if hasattr(c, "document")]
    assert sent == ["Нейросети и IT.bat"]


def test_helper_cache_and_single_process():
    from bot.core.helper import Helper

    class Slow(Helper):
        calls: list = []

        async def _exec(self, *args, stdin=None):
            self.calls.append(args)
            await asyncio.sleep(0.01)
            return [] if args[0] != "add" else {"ok": True}

    async def scenario():
        helper = Slow(("x",))
        await asyncio.gather(*[helper.query("list") for _ in range(5)])
        await helper.query("list")
        assert helper.calls == [("list",)]
        await helper.change("add", "n")  # изменение сбрасывает кэш
        await helper.query("list")
        assert helper.calls == [("list",), ("add", "n"), ("list",)]
        reading = asyncio.create_task(helper.query("stats"))
        await asyncio.sleep(0.002)
        helper.forget()  # пока читали, что-то поменялось: ответ не кэшируется
        await reading
        assert "stats" not in helper.cache
    asyncio.run(scenario())


def test_routes_cache_per_site():
    class Counting(FakeRoutes):
        asked: list = []

        async def _get(self, params):
            self.asked.append([v for _, v in params])
            return await super()._get(params)

    routes = Counting()
    asyncio.run(routes.build(["a.com"], "bat"))
    asyncio.run(routes.build(["a.com", "b.com"], "bat"))
    assert routes.asked == [["group"], ["cidr4", "a.com"], ["cidr4", "b.com"]]


def test_batch_and_prune(tmp_path):
    from bot.core.db import DB
    db = DB(str(tmp_path / "d.sqlite"))
    with pytest.raises(RuntimeError):
        with db.batch():
            db.add_admin(1)
            raise RuntimeError
    assert db.admins() == []
    db.log(1, "x")
    db.prune(time.time() + 200 * 86400)
    assert db.journal() == []


def test_bot_single_service(tmp_path, monkeypatch):
    from bot.modules import routes as routes_module
    from tests.test_bot import Env

    env = Env(tmp_path)
    monkeypatch.setattr(routes_module, "routes", FakeRoutes())
    buttons = [b.callback_data for c in env.press(OWNER, "rt:it-kompanii-i-ai") if getattr(c, "reply_markup", None)
               for row in c.reply_markup.inline_keyboard for b in row]
    assert {"rta:it-kompanii-i-ai", "rv:a.com", "rv:b.com"} <= set(buttons)
    for data, name in (("rv:b.com", "b.com.bat"), ("rta:it-kompanii-i-ai", "Нейросети и IT.bat")):
        assert [c.document.filename for c in env.press(OWNER, data) if hasattr(c, "document")] == [name]
