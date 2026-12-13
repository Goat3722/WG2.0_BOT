#!/bin/bash
# После установки AmneziaWG: восстановление данных и запуск бота.
set -euo pipefail
export HOME=/root DEBIAN_FRONTEND=noninteractive
DEST=/opt/vpn-setup
DATA="$DEST/data"
. "$DEST/answers"
M=/root/awg/manage_amneziawg.sh
CFG=/root/awg/awgsetup_cfg.init
CONF=/etc/amnezia/amneziawg/awg0.conf

apt-get update -q
apt-get install -y -q python3-venv git gnupg nftables qrencode

# Обновлённое ядро заработает после будущей перезагрузки: модуль должен быть собран и под него
newest=$(ls /lib/modules | sort -V | tail -1)
[ -e "/lib/modules/$newest/build" ] || apt-get install -y -q "linux-headers-$newest" || true
dkms autoinstall -k "$newest" || true
kernel_note=
modinfo -k "$newest" amneziawg >/dev/null 2>&1 \
    || kernel_note=" ⚠️ Модуль не собрался под новое ядро $newest: не перезагружайте сервер, смотрите /var/log/vpn-setup.log"

if [ -f "$DATA/awg_backup.tar.gz" ] && [ ! -e "$DEST/restored" ]; then
    nic=$(ip -4 route show default | awk '{print $5; exit}')
    install -d -m 700 /root/awg/backups
    cp "$DATA/awg_backup.tar.gz" /root/awg/backups/awg_backup_2000-01-01_00-00-00.000.tar.gz
    bash $M restore /root/awg/backups/awg_backup_2000-01-01_00-00-00.000.tar.gz --yes
    # На новом сервере сетевой интерфейс может называться иначе
    was=$(grep -oE 'POSTROUTING -o [A-Za-z0-9._-]+' "$CONF" | head -1 | awk '{print $3}')
    if [ -n "$was" ] && [ "$was" != "$nic" ]; then
        systemctl stop awg-quick@awg0
        sed -i "/^Post\(Up\|Down\)/ s/-o $was /-o $nic /g" "$CONF"
        systemctl start awg-quick@awg0
    fi
    sed -i "s/^export AWG_ENDPOINT=.*/export AWG_ENDPOINT='$ENDPOINT'/" "$CFG"
    for name in $(sed -n 's/^#_Name = //p' "$CONF"); do bash $M regen "$name"; done
    touch "$DEST/restored"
fi

rm -rf /opt/awg-bot && install -d -m 755 /opt/awg-bot
cp -r "$DEST/code/." /opt/awg-bot/
chmod -R u=rwX,go=rX /opt/awg-bot

install -d -m 700 /etc/awg-bot /var/lib/awg-helper
( umask 077; cat > /etc/awg-bot/env <<ENV
BOT_TOKEN=$BOT_TOKEN
OWNER_ID=$OWNER_ID
DOMAIN=$DOMAIN
WEB_PORT=8080
SERVER_ENDPOINT=$ENDPOINT
BACKUP_PASSWORD=$BACKUP_PASSWORD
BACKUP_HOUR=4
CONFIG_TTL_MINUTES=5
DISK_ALERT_PERCENT=85
ENV
)
[ ! -f "$DATA/blocked.json" ] || install -m 600 "$DATA/blocked.json" /var/lib/awg-helper/blocked.json

bash /opt/awg-bot/deploy/install.sh
if [ -f "$DATA/bot.sqlite" ]; then
    systemctl stop awg-bot
    install -o awgbot -g awgbot -m 600 "$DATA/bot.sqlite" /var/lib/awg-bot/bot.sqlite
    systemctl start awg-bot
fi

systemctl disable vpn-setup.service
rm -f /etc/systemd/system/vpn-setup.service
# Токен передаётся через stdin, чтобы не светиться в списке процессов
curl -sS -m 20 -K - >/dev/null <<CURL || true
url = "https://api.telegram.org/bot$BOT_TOKEN/sendMessage"
data = "chat_id=$OWNER_ID"
data-urlencode = "text=✅ Установка VPN завершена. Напишите /start$kernel_note"
CURL
rm -rf "$DEST"
echo "=== ГОТОВО $(date -Is)"
