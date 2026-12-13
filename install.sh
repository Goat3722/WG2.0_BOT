#!/bin/bash
# Установка на чистый сервер из клона репозитория: bash install.sh
set -euo pipefail
src=$(dirname "$(realpath "$0")")
[ "$(id -u)" = 0 ] || { echo "Запустите под root"; exit 1; }
umask 077
work=$(mktemp -d /root/vpn-setup.XXXXXX)
# Копируется вместе с .git, чтобы потом работал update.sh
cp -a "$src" "$work/code"
rm -rf "$work/code/venv"
exec bash "$work/code/deploy/setup.sh" "$work"
