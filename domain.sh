#!/bin/bash
# Подключает мини-приложение к домену или меняет домен: bash domain.sh vpn.example.com
# Конфиги клиентов не меняются.
set -euo pipefail
die() { echo "Ошибка: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "запустите под root"
domain=${1:-}
[[ "$domain" =~ ^([a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}$ ]] || die "укажите домен, например: bash $0 vpn.example.com"
env=/etc/awg-bot/env
[ -f "$env" ] || die "бот здесь не установлен"

ip=$(ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p')
resolved=$(getent ahostsv4 "$domain" | awk 'NR==1{print $1}' || true)
[ "$resolved" = "$ip" ] || echo "ВНИМАНИЕ: $domain указывает на '${resolved:-никуда}', а не на $ip. Пока DNS не исправлен, HTTPS не заработает."

if grep -q '^DOMAIN=' "$env"; then sed -i "s/^DOMAIN=.*/DOMAIN=$domain/" "$env"; else echo "DOMAIN=$domain" >> "$env"; fi
bash "$(dirname "$(realpath "$0")")/deploy/install.sh"
echo "Готово: https://$domain (сертификат выпускается около минуты). Кнопка «Панель» в боте обновится сама."
