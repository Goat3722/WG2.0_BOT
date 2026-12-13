#!/bin/bash
# Мастер установки: задаёт вопросы и запускает фоновую установку, переживающую перезагрузки.
# Использование: setup.sh РАБОЧАЯ_ПАПКА (внутри code/ и, для переноса, data/)
set -euo pipefail
WORK=$(realpath "$1")
DATA="$WORK/data"
DEST=/opt/vpn-setup

die() { echo "Ошибка: $*" >&2; exit 1; }
old() { [ -f "$DATA/env" ] && sed -n "s/^$1=//p" "$DATA/env" | tail -1 || true; }

. /etc/os-release
[ "$VERSION_ID" = "24.04" ] && [ "$(uname -m)" = x86_64 ] || die "нужна Ubuntu 24.04 x86_64"
case "$(systemd-detect-virt || true)" in openvz|lxc*) die "нужна виртуализация KVM, не OpenVZ/LXC" ;; esac
[ ! -e /etc/amnezia/amneziawg/awg0.conf ] || die "AmneziaWG здесь уже установлен. Нужен чистый сервер"

ip=$(ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p')
ssh_port=$(sshd -T 2>/dev/null | sed -n 's/^port //p' | head -1); ssh_port=${ssh_port:-22}

ask() { # ask ПЕРЕМЕННАЯ "вопрос" "по умолчанию" 'регулярка' [secret]
    local value shown="$3"
    [ "${5:-}" != secret ] || { [ -z "$3" ] || shown="оставить прежний"; }
    while true; do
        if [ "${5:-}" = secret ]; then read -rsp "$2${shown:+ [$shown]}: " value; echo
        else read -rp "$2${shown:+ [$shown]}: " value; fi
        value=${value:-$3}
        [[ "$value" =~ ^($4)$ ]] && break
        echo "  Неверный формат, попробуйте ещё раз."
    done
    printf -v "$1" %s "$value"
}

echo "=== Установка VPN с Telegram-ботом ==="
echo "Адрес этого сервера: $ip"
[ -d "$DATA" ] && echo "Режим переноса: ключи, клиенты и история будут восстановлены."
ask BOT_TOKEN "Токен бота от @BotFather" "$(old BOT_TOKEN)" '[0-9]{6,12}:[A-Za-z0-9_-]{30,}' secret
ask OWNER_ID "Ваш числовой Telegram ID (узнать: @userinfobot)" "$(old OWNER_ID)" '[0-9]{4,15}'
echo "Домен нужен для мини-приложения. Его A-запись должна указывать на $ip. Без домена нажмите Enter."
ask DOMAIN "Домен" "$(old DOMAIN)" '([a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}|'
if [ -n "$DOMAIN" ]; then
    resolved=$(getent ahostsv4 "$DOMAIN" | awk 'NR==1{print $1}' || true)
    [ "$resolved" = "$ip" ] || echo "  ВНИМАНИЕ: $DOMAIN сейчас указывает на '${resolved:-никуда}', а не на $ip. Исправьте DNS, иначе HTTPS и клиенты не заработают."
fi
ENDPOINT=${DOMAIN:-$ip}
ask ENDPOINT "Адрес, который будет в конфигах клиентов" "$ENDPOINT" '[a-zA-Z0-9.-]+'
ask SSH_PORT "Порт SSH (фаервол оставит открытым только его)" "$ssh_port" '[0-9]{1,5}'

if [ -d "$DATA" ]; then
    tmp=$(mktemp -d); tar xzf "$DATA/awg_backup.tar.gz" -C "$tmp"
    cfg="$tmp/clients/awgsetup_cfg.init"
    from() { sed -n "s/^export $1=//p" "$cfg" | tr -d "'" | tail -1; }
    PORT=$(from AWG_PORT); PROTOCOL=$(from AWG_PROTOCOL); SUBNET=$(from AWG_TUNNEL_SUBNET); SERVER_NAME=$(from AWG_SERVER_NAME)
    rm -rf "$tmp"
    PORT=${PORT:-39943}; PROTOCOL=${PROTOCOL:-2.0}; SUBNET=${SUBNET:-10.9.9.1/24}; SERVER_NAME=${SERVER_NAME:-VPN}
    echo "Из бэкапа: порт $PORT/udp, протокол $PROTOCOL, подсеть $SUBNET"
else
    ask PORT "UDP-порт VPN" 39943 '[0-9]{2,5}'
    echo "Протокол 2.0 подключает роутеры (Keenetic и др.), 3.1 новее, но только для свежих приложений."
    ask PROTOCOL "Протокол" 2.0 '2\.0|3\.1'
    ask SUBNET "Подсеть VPN (адрес сервера/маска)" 10.9.9.1/24 '10\.[0-9]{1,3}\.[0-9]{1,3}\.1/24'
    ask SERVER_NAME "Имя сервера в приложении" VPN '[A-Za-z0-9_-]{1,32}'
fi
echo "Пароль бэкапа: 8–64 символа (латиница, цифры, _.!@#%+=-). Без него бэкап не открыть."
ask BACKUP_PASSWORD "Пароль бэкапа" "$(old BACKUP_PASSWORD)" '[A-Za-z0-9_.!@#%+=-]{8,64}' secret

app=нет; [ -z "$DOMAIN" ] || app="https://$DOMAIN"
cat <<SUMMARY

Адрес в конфигах: $ENDPOINT, порт $PORT/udp, протокол $PROTOCOL
Мини-приложение: $app
Сервер будет обновлён и ДВАЖДЫ перезагружен, включится фаервол (SSH на порту $SSH_PORT).
SUMMARY
read -rp "Начинать? (да/нет): " go
[[ "$go" =~ ^(да|Да|yes|y)$ ]] || { rm -rf "$WORK"; die "отменено"; }

umask 077
rm -rf "$DEST"; mv "$WORK" "$DEST"
for v in BOT_TOKEN OWNER_ID DOMAIN ENDPOINT SSH_PORT PORT PROTOCOL SUBNET SERVER_NAME BACKUP_PASSWORD; do
    printf '%s=%q\n' "$v" "${!v}"
done > "$DEST/answers"
cat > /etc/systemd/system/vpn-setup.service <<UNIT
[Unit]
Description=VPN setup (temporary)
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
TimeoutStartSec=infinity
ExecStart=/bin/bash $DEST/code/deploy/continue.sh
StandardOutput=append:/var/log/vpn-setup.log
StandardError=append:/var/log/vpn-setup.log

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable vpn-setup.service
systemctl start --no-block vpn-setup.service
cat <<DONE

Установка пошла (10–20 минут). SSH оборвётся при перезагрузках — это нормально.
Ход: tail -f /var/log/vpn-setup.log
Когда всё будет готово, бот пришлёт вам сообщение (сначала напишите ему /start).
DONE
