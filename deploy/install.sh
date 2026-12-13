#!/bin/bash
# Установка и обновление бота и мини-приложения. Запускать под root.
set -euo pipefail
cd "$(dirname "$0")/.."
export DEBIAN_FRONTEND=noninteractive
domain=$(sed -n 's/^DOMAIN=//p' /etc/awg-bot/env | tail -1)

id awgbot >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin awgbot
[ -x venv/bin/python ] || python3 -m venv venv
./venv/bin/pip install -q -r requirements.txt
install -o root -g root -m 755 helper/awgbot-helper /usr/local/sbin/awgbot-helper
visudo -cqf deploy/sudoers
install -o root -g root -m 440 deploy/sudoers /etc/sudoers.d/awgbot
install -d -m 700 /var/lib/awg-helper
install -m 644 deploy/awg-bot.service deploy/awgbot-block.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable awg-bot awgbot-block
systemctl restart awgbot-block

if [ -n "$domain" ]; then
    command -v caddy >/dev/null || { apt-get update -q; apt-get install -y -q caddy; }
    sed "s/__DOMAIN__/$domain/" deploy/Caddyfile > /etc/caddy/Caddyfile
    ufw allow 80/tcp comment 'HTTPS certificate' >/dev/null
    ufw allow 443/tcp comment 'Mini App' >/dev/null
    systemctl enable caddy
    systemctl restart caddy
fi
systemctl restart awg-bot
