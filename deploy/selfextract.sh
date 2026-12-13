#!/bin/bash
# Самораспаковывающийся установщик VPN с Telegram-ботом. Запуск: bash ИМЯ_ФАЙЛА.sh
set -euo pipefail
MODE=__MODE__
[ "$(id -u)" = 0 ] || { echo "Запустите под root"; exit 1; }
umask 077
work=$(mktemp -d /root/vpn-setup.XXXXXX)
payload() { sed -n '/^__PAYLOAD__$/,$p' "$0" | tail -n +2 | base64 -d; }
if [ "$MODE" = restore ]; then
    command -v gpg >/dev/null || { apt-get update -q && apt-get install -y -q gnupg; }
    ok=
    for _ in 1 2 3; do
        read -rsp "Пароль бэкапа: " pass </dev/tty; echo
        if payload | gpg --batch --quiet --pinentry-mode loopback --passphrase-fd 3 -d 3<<<"$pass" 2>/dev/null \
            | tar xz -C "$work" 2>/dev/null; then ok=1; break; fi
        echo "Не подходит."
    done
    unset pass
    [ -n "$ok" ] || { rm -rf "$work"; echo "Расшифровать не удалось."; exit 1; }
else
    payload | tar xz --no-same-owner -C "$work"
fi
exec bash "$work/code/deploy/setup.sh" "$work" </dev/tty
__PAYLOAD__
