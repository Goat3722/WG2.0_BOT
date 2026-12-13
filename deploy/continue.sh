#!/bin/bash
# Запускается службой vpn-setup. Перезагрузки не нужны; одна остаётся запасной, если без неё не получилось.
set -euo pipefail
# needrestart не должен перезапускать службы (и саму установку) посреди apt
export HOME=/root DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1
DEST=/opt/vpn-setup
. "$DEST/answers"
cd /root
INSTALLER=/root/install_amneziawg.sh
URL=https://github.com/bivlked/amneziawg-installer/releases/download/v6.8.0/install_amneziawg.sh
SHA=0f417938346894ac7fa586babc4afa2cc857af2c3a4f8d4cbcb9b74f80202972

if [ ! -e /etc/amnezia/amneziawg/awg0.conf ] || [ -e /root/awg/setup_state ]; then
    [ -f "$INSTALLER" ] || wget -q -O "$INSTALLER" "$URL"
    echo "$SHA  $INSTALLER" | sha256sum -c
    tries=0
    while true; do
        rc=0
        bash "$INSTALLER" --protocol="$PROTOCOL" --preset=default --port="$PORT" --subnet="$SUBNET" \
            --disallow-ipv6 --route-all --isolation=on --server-name="$SERVER_NAME" --endpoint="$ENDPOINT" \
            --ssh-port="$SSH_PORT" --no-psk --keep-packages --no-reboot --yes </dev/null || rc=$?
        [ "$rc" != 0 ] || break
        tries=$((tries + 1))
        # 75: установщик просит перезагрузку. Продолжаем сразу: модуль DKMS соберётся и под текущее ядро
        if [ "$rc" = 75 ] && [ "$tries" -le 3 ]; then
            rm -f /root/awg/.boot_id_before_step2  # иначе шаг 2 откажется идти без перезагрузки
            continue
        fi
        if [ ! -e "$DEST/rebooted" ]; then
            echo "=== Без перезагрузки не получилось (код $rc). Перезагружаю сервер один раз, установка продолжится сама."
            touch "$DEST/rebooted"
            systemctl reboot
            exit 0
        fi
        exit "$rc"
    done
fi
bash "$DEST/code/deploy/finish.sh"
