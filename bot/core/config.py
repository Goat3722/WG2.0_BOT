import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    token: str
    owner_id: int
    db_path: str
    config_ttl: int  # секунды
    helper: tuple = ("/usr/bin/sudo", "-n", "/usr/local/sbin/awgbot-helper")
    disk_alert: int = 85
    backup_hour: int = 4
    domain: str = ""
    web_port: int = 8080


def load(env=os.environ) -> Config:
    token = env.get("BOT_TOKEN", "").strip()
    owner = env.get("OWNER_ID", "").strip()
    if not token or not owner.isdigit():
        raise SystemExit("Заполните BOT_TOKEN и OWNER_ID в /etc/awg-bot/env")
    state = env.get("STATE_DIRECTORY", "/var/lib/awg-bot")
    return Config(token=token, owner_id=int(owner), db_path=os.path.join(state, "bot.sqlite"),
                  config_ttl=int(env.get("CONFIG_TTL_MINUTES") or 5) * 60,
                  disk_alert=int(env.get("DISK_ALERT_PERCENT") or 85),
                  backup_hour=int(env.get("BACKUP_HOUR") or 4),
                  domain=env.get("DOMAIN", "").strip(),
                  web_port=int(env.get("WEB_PORT") or 8080))
