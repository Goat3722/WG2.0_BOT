"""API мини-приложения. Роль проверяется на каждом запросе."""
import base64
import logging
import time
from pathlib import Path

from aiogram.exceptions import TelegramAPIError
from aiogram.types import BufferedInputFile
from aiohttp import web

from bot.core import cert, dashboard, dns, version
from bot.core.backup import send_backup, send_installer
from bot.core.helper import HelperError
from bot.core.routes import Routes, server_ip
from bot.core.service import Invalid, Service, term_until
from bot.core.ui import esc
from bot.modules.backup import hour_of
from bot.web import auth

log = logging.getLogger("awg-bot")
STATIC = Path(__file__).resolve().parents[2] / "webapp"
CTX = web.AppKey("ctx", dict)
CSP = ("default-src 'self'; script-src 'self' https://telegram.org; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
       "object-src 'none'; base-uri 'none'; frame-ancestors https://web.telegram.org")


def role_of(ctx, uid: int) -> str | None:
    if uid == ctx["config"].owner_id:
        return "owner"
    return "admin" if uid in ctx["db"].admins() else None


@web.middleware
async def guard(request: web.Request, handler):
    ctx = request.app[CTX]
    try:
        if request.path.startswith("/api/") and request.path != "/api/auth":
            header = request.headers.get("Authorization", "")
            uid = auth.verify(header.removeprefix("Bearer "), ctx["config"].token)
            role = uid and role_of(ctx, uid)
            if not role:
                return web.json_response({"error": "Нет доступа"}, status=401)
            request["uid"], request["role"] = uid, role
        response = await handler(request)
    except (Invalid, HelperError) as exc:
        response = web.json_response({"error": str(exc)}, status=400)
    except TelegramAPIError:
        response = web.json_response({"error": "Telegram не принял сообщение. Напишите боту /start"}, status=502)
    except web.HTTPException:
        raise
    except Exception as exc:
        log.error("API %s: %s", request.path, type(exc).__name__, exc_info=exc)
        response = web.json_response({"error": "Ошибка на сервере"}, status=500)
    response.headers.update({"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
                             "Referrer-Policy": "no-referrer",
                             "Cache-Control": "public, max-age=31536000, immutable"
                             if request.path.startswith("/static/assets/") else "no-store"})
    return response


async def body(request) -> dict:
    try:
        data = await request.json()
    except ValueError:
        raise Invalid("Неверный запрос") from None
    if not isinstance(data, dict):
        raise Invalid("Неверный запрос")
    return data


def owner_only(request):
    if request["role"] != "owner":
        raise web.HTTPForbidden(text='{"error": "Только для владельца"}', content_type="application/json")


async def login(request):
    ctx = request.app[CTX]
    uid = auth.user_from_init_data(str((await body(request)).get("initData", "")), ctx["config"].token)
    role = uid and role_of(ctx, uid)
    if not role:
        return web.json_response({"error": "Нет доступа"}, status=401)
    return web.json_response({"token": auth.issue(uid, ctx["config"].token), "role": role})


async def overview(request):
    ctx = request.app[CTX]
    out = await dashboard.summary(request["role"], ctx["db"], ctx["config"], ctx["helper"])
    del out["clients"]  # главный экран их не показывает, а при сотнях клиентов это лишние килобайты
    return web.json_response(out)


async def clients(request):
    return web.json_response(await request.app[CTX]["service"].clients())


async def client(request):
    service = request.app[CTX]["service"]
    name = request.match_info["name"]
    return web.json_response({**await service.client(name), "history": service.history(name)})


async def add(request):
    ctx, data = request.app[CTX], await body(request)
    name = data.get("name")
    term = term_until(data["until"]) if data.get("until") else data.get("term") or None
    await ctx["service"].add(name, term, data.get("limit_gb") or 0)
    ctx["db"].log(request["uid"], "add", name)
    return web.json_response({"ok": True})


async def config_view(request):
    ctx = request.app[CTX]
    await ctx["service"].client(request.match_info["name"])
    data = await ctx["helper"].query("files", request.match_info["name"])
    ctx["db"].log(request["uid"], "config_view", request.match_info["name"])
    return web.json_response({"conf": base64.b64decode(data["conf"]).decode(),
                              "qr": data.get("qr")})


async def send_to_chat(ctx, uid: int, name: str):
    """Конфиг в чат запросившего; сообщения удалятся по таймеру."""
    bot, db, ttl = ctx["bot"], ctx["db"], ctx["config"].config_ttl
    data = await ctx["helper"].query("files", name)
    sent = [await bot.send_document(
        uid, BufferedInputFile(base64.b64decode(data["conf"]), filename=f"{name}.conf"),
        caption=f"{esc(name)}: удалится через {ttl // 60} мин")]
    if data.get("qr"):
        sent.append(await bot.send_photo(
            uid, BufferedInputFile(base64.b64decode(data["qr"]), filename=f"{name}.png")))
    for message in sent:
        db.doom(uid, message.message_id, int(time.time()) + ttl)


async def action(request):
    ctx, data = request.app[CTX], await body(request)
    service, name, what = ctx["service"], request.match_info["name"], request.match_info["action"]
    await service.client(name)
    target = name
    if what == "delete":
        await service.remove(name)
    elif what == "regen":
        await service.regen(name)
    elif what == "rename":
        await service.rename(name, data.get("new"))
        target = f"{name} → {data.get('new')}"
    elif what == "expiry":
        if data.get("until"):
            await service.expiry(name, "set", term_until(data["until"]))
        else:
            await service.expiry(name, data.get("mode"), data.get("term"))
    elif what == "limit":
        await service.set_limit(name, data.get("limit_gb"))
    elif what == "block":
        await service.block(name, bool(data.get("blocked")))
        target = f"{name} {'выкл' if data.get('blocked') else 'вкл'}"
    elif what == "send":
        await send_to_chat(ctx, request["uid"], name)
    else:
        raise Invalid("Неизвестное действие")
    ctx["db"].log(request["uid"], what, target)
    return web.json_response({"ok": True})


async def routes_catalog(request):
    return web.json_response(await request.app[CTX]["routes"].catalog())


async def routes_send(request):
    ctx, data = request.app[CTX], await body(request)
    files, caption = await ctx["routes"].build(data.get("sites"), data.get("format"), data.get("mode") or "nets")
    for name, content in files:
        await ctx["bot"].send_document(request["uid"], BufferedInputFile(content, filename=name),
                                       caption=esc(caption))
        ctx["db"].log(request["uid"], "routes", name)
    return web.json_response({"ok": True, "info": caption, "files": [name for name, _ in files]})


async def dns_catalog(_):
    return web.json_response(dns.catalog())


async def update_info(request):
    """Без ?check=1 только текущая версия и ход обновления: GitHub не опрашивается."""
    owner_only(request)
    out = {"current": version.CURRENT, "status": version.status()}
    if request.query.get("check"):
        out.update(await version.latest())
    return web.json_response(out)


async def settings(request):
    ctx = request.app[CTX]
    db, config = ctx["db"], ctx["config"]
    out = {"role": request["role"], **dashboard.prefs(db), "all_blocks": dashboard.BLOCKS,
           "server": {"ip": server_ip(), "domain": config.domain,
                      "ssl_until": await cert.expires_at(config.domain) if config.domain else None}}
    if request["role"] == "owner":
        out.update(admins=db.admins(), owner=config.owner_id, backup_hour=hour_of(config, db),
                   backup_last=db.get("backup_last"), journal=db.journal())
    return web.json_response(out)


async def settings_action(request):
    ctx, data = request.app[CTX], await body(request)
    db, config, bot, helper = ctx["db"], ctx["config"], ctx["bot"], ctx["helper"]
    what, target = request.match_info["action"], ""
    if what == "restart":
        result = await helper.change("restart")
        if not result.get("active"):
            raise Invalid("VPN не поднялся")
    else:
        owner_only(request)
        if what in ("admin_add", "admin_del"):
            target = str(data.get("id", "")).strip()
            if not (target.isascii() and target.isdigit() and len(target) <= 15) or int(target) == config.owner_id:
                raise Invalid("Нужен числовой Telegram ID, не ваш")
            db.add_admin(int(target)) if what == "admin_add" else db.del_admin(int(target))
        elif what == "look":
            dashboard.save(db, data.get("title"), data.get("note"), data.get("blocks"))
        elif what == "backup_hour":
            hour = data.get("hour")
            if not isinstance(hour, int) or not 0 <= hour <= 23:
                raise Invalid("Час от 0 до 23")
            db.set("backup_hour", str(hour))
        elif what == "backup_password":
            await helper.set_password(str(data.get("password", "")))
        elif what == "backup_now":
            await send_backup(bot, config, helper)
            db.set("backup_last", time.strftime("%d.%m.%Y %H:%M"))
        elif what == "update":
            await helper.change("update")
        elif what == "installer":
            await send_installer(bot, request["uid"])
        else:
            raise Invalid("Неизвестное действие")
    db.log(request["uid"], what, target)
    return web.json_response({"ok": True})


def build_app(bot, config, db, helper) -> web.Application:
    app = web.Application(middlewares=[guard], client_max_size=64 * 1024)
    app[CTX] = {"bot": bot, "config": config, "db": db, "helper": helper, "service": Service(helper, db),
                "routes": Routes(server_ip())}
    app.router.add_post("/api/auth", login)
    app.router.add_get("/api/overview", overview)
    app.router.add_get("/api/clients", clients)
    app.router.add_post("/api/clients", add)
    app.router.add_get("/api/clients/{name}", client)
    app.router.add_get("/api/clients/{name}/config", config_view)
    app.router.add_post("/api/clients/{name}/{action}", action)
    app.router.add_get("/api/settings", settings)
    app.router.add_get("/api/update", update_info)
    app.router.add_get("/api/routes", routes_catalog)
    app.router.add_get("/api/dns", dns_catalog)
    app.router.add_post("/api/routes/send", routes_send)
    app.router.add_post("/api/settings/{action}", settings_action)

    async def index(_):
        return web.FileResponse(STATIC / "index.html")

    app.router.add_get("/", index)
    app.router.add_static("/static/", STATIC)
    return app
