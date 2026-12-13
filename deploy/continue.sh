#!/bin/bash
# Запускается службой vpn-setup, повторно после каждой перезагрузки.
set -euo pipefail
export HOME=/root DEBIAN_FRONTEND=noninteractive
DEST=/opt/vpn-setup
. "$DEST/answers"
cd /root
INSTALLER=/root/install_amneziawg.sh
URL=https://github.com/bivlked/amneziawg-installer/releases/download/v6.8.0/install_amneziawg.sh
SHA=0f417938346894ac7fa586babc4afa2cc857af2c3a4f8d4cbcb9b74f80202972

if [ ! -e /etc/amnezia/amneziawg/awg0.conf ] || [ -e /root/awg/setup_state ]; then
    [ -f "$INSTALLER" ] || wget -q -O "$INSTALLER" "$URL"
    echo "$SHA  $INSTALLER" | sha256sum -c
    bash "$INSTALLER" --protocol="$PROTOCOL" --preset=default --port="$PORT" --subnet="$SUBNET" \
        --disallow-ipv6 --route-all --isolation=on --server-name="$SERVER_NAME" --endpoint="$ENDPOINT" \
        --ssh-port="$SSH_PORT" --no-psk --keep-packages --yes </dev/null
fi
bash "$DEST/code/deploy/finish.sh"
