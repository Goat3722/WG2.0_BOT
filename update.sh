#!/bin/bash
# Забирает новую версию из репозитория и перезапускает бота.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Запустите под root"; exit 1; }
cd /opt/awg-bot
[ -d .git ] || { echo "Этот бот установлен из файла, а не из репозитория: обновлять неоткуда"; exit 1; }
git pull --ff-only
bash deploy/install.sh
echo "Обновлено: $(git log -1 --format='%h %s')"
