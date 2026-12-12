#!/bin/bash
# Установка и обновление бота. Запускать под root.
set -euo pipefail
cd "$(dirname "$0")/.."
id awgbot >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin awgbot
[ -x venv/bin/python ] || python3 -m venv venv
./venv/bin/pip install -q -r requirements.txt
install -o root -g root -m 755 helper/awgbot-helper /usr/local/sbin/awgbot-helper
visudo -cqf deploy/sudoers
install -o root -g root -m 440 deploy/sudoers /etc/sudoers.d/awgbot
install -m 644 deploy/awg-bot.service /etc/systemd/system/awg-bot.service
systemctl daemon-reload
systemctl enable awg-bot
systemctl restart awg-bot
