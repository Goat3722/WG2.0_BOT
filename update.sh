#!/bin/bash
# Обновляет бота и мини-приложение до последнего релиза. Настройки, клиенты, ключи и статистика остаются.
# VPN не перезапускается. Если новая версия не запустится, вернётся прежняя.
#
#   bash /opt/awg-bot/update.sh            обновить
#   bash /opt/awg-bot/update.sh --force    поставить последний релиз заново
# Любая старая установка, в том числе из файла:
#   bash <(curl -fsSL https://raw.githubusercontent.com/Goat3722/WG2.0_BOT/main/update.sh)
#
# Всё в функциях: файл на ходу заменяется новой версией, а bash должен уже прочитать его целиком.
set -euo pipefail

APP=/opt/awg-bot
ENV=/etc/awg-bot/env
DB=/var/lib/awg-bot/bot.sqlite
KEEP=/var/lib/awg-helper/update   # копия прежней версии
STATUS=/run/awg-bot-update.json   # читает бот
# Переменные AWG_UPDATE_* нужны для проверки обновления; бот их не передаёт
REPO=${AWG_UPDATE_REPO:-https://github.com/Goat3722/WG2.0_BOT.git}
API=https://api.github.com/repos/Goat3722/WG2.0_BOT/releases/latest
STATE=running TARGET=""

status() { # status СОСТОЯНИЕ ТЕКСТ
    STATE=$1
    python3 -I -c 'import json,sys,time; json.dump({"state": sys.argv[1], "text": sys.argv[2], "version": sys.argv[3], "at": int(time.time())}, open(sys.argv[4], "w"), ensure_ascii=False)' \
        "$1" "$2" "${TARGET#v}" "$STATUS"
    chmod 644 "$STATUS"
    echo "== $2"
}

tell() { # сообщение владельцу; токен идёт через stdin, чтобы не светиться в списке процессов
    local token owner
    token=$(sed -n 's/^BOT_TOKEN=//p' "$ENV" | tail -1)
    owner=$(sed -n 's/^OWNER_ID=//p' "$ENV" | tail -1)
    curl -sS -m 20 -K - >/dev/null 2>&1 <<CURL || true
url = "https://api.telegram.org/bot$token/sendMessage"
data = "chat_id=$owner"
data-urlencode = "text=$1"
CURL
}

die() { status failed "$1"; exit 1; }

finished() { # если скрипт оборвался, бот не должен вечно ждать
    local code=$?
    [ -z "${tmp:-}" ] || rm -rf "${tmp:?}"
    [ "$STATE" != running ] || status failed "Обновление прервалось (код $code). Журнал: /var/log/awg-bot-update.log"
}

alive() { # служба запущена, мини-приложение отвечает
    systemctl is-active --quiet awg-bot || return 1
    [ -z "$(sed -n 's/^DOMAIN=//p' "$ENV" | tail -1)" ] && return 0
    local port
    port=$(sed -n 's/^WEB_PORT=//p' "$ENV" | tail -1)
    curl -fsS -m 10 -o /dev/null "http://127.0.0.1:${port:-8080}/"
}

healthy() { # после установки: полминуты без перезапусков
    sleep "${AWG_UPDATE_WAIT:-30}"
    [ "$(systemctl show -p NRestarts --value awg-bot)" = 0 ] && alive
}

# Ниже всё соединено через &&: внутри if и || bash не останавливается на ошибке сам

put_code() { # put_code КАТАЛОГ: заменить код, окружение Python оставить
    [ -f "$1/deploy/install.sh" ] &&
        find "$APP" -mindepth 1 -maxdepth 1 ! -name venv -exec rm -rf {} + &&
        cp -a "$1/." "$APP/" &&
        chown -R root:root "$APP" &&
        chmod -R u=rwX,go=rX "$APP"
}

save_current() {
    rm -rf "$KEEP" &&
        install -d -m 700 "$KEEP" &&
        tar czf "$KEEP/code.tar.gz" -C "$APP" --exclude=./venv --exclude=./frontend/node_modules . &&
        cp -p "$ENV" "$KEEP/env" &&
        { [ ! -f "$DB" ] || python3 -I -c 'import sqlite3,sys; sqlite3.connect(sys.argv[1]).backup(sqlite3.connect(sys.argv[2]))' "$DB" "$KEEP/bot.sqlite"; }
}

roll_back() {
    echo "== Возвращаю прежнюю версию"
    mkdir "$tmp/old" &&
        tar xzf "$KEEP/code.tar.gz" -C "$tmp/old" &&
        { systemctl stop awg-bot || true; } &&
        put_code "$tmp/old" &&
        cp -p "$KEEP/env" "$ENV" &&
        # база могла уже измениться под новую версию
        { [ ! -f "$KEEP/bot.sqlite" ] || cat "$KEEP/bot.sqlite" > "$DB"; } &&
        bash "$APP/deploy/install.sh"
}

main() {
    local force=0 current before=0
    [ "${1:-}" != --force ] || force=1
    [ "$(id -u)" = 0 ] || { echo "Запустите под root"; exit 1; }
    [ -f "$ENV" ] && [ -d "$APP" ] || { echo "Бот здесь не установлен. Сначала: bash install.sh"; exit 1; }
    exec 9>/run/awg-bot-update.lock
    flock -n 9 || { echo "Обновление уже идёт"; exit 1; }
    export HOME=/root DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1
    umask 022
    trap finished EXIT
    status running "Проверяю, что нового"

    command -v git >/dev/null || { apt-get update -q && apt-get install -y -q git; } || die "Не удалось установить git"
    TARGET=${AWG_UPDATE_TAG:-$(curl -fsS -m 30 -H 'User-Agent: awg-bot' "$API" |
        python3 -I -c 'import json,sys; print(json.load(sys.stdin)["tag_name"])')} || die "GitHub не отвечает, попробуйте позже"
    [[ "$TARGET" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "Непонятная версия на GitHub: $TARGET"
    current=$(cat "$APP/VERSION" 2>/dev/null || echo 0.0.0)
    if [ "$force" = 0 ] && [ "$(printf '%s\n%s\n' "${TARGET#v}" "$current" | sort -V | tail -1)" = "$current" ]; then
        status latest "Уже последняя версия ($current)"
        return
    fi
    [ "$(df -Pm "$APP" | awk 'NR==2{print $4}')" -ge 500 ] || die "Мало места на диске, нужно хотя бы 500 МБ"

    status running "Скачиваю $TARGET"
    tmp=$(mktemp -d)
    git clone -q "$REPO" "$tmp/new" && git -C "$tmp/new" checkout -q -B main "refs/tags/$TARGET" \
        || die "Не удалось скачать $TARGET"
    [ -f "$tmp/new/deploy/install.sh" ] || die "В релизе $TARGET нет установщика"
    # свой адрес репозитория и настройки git остаются
    [ ! -f "$APP/.git/config" ] || cp "$APP/.git/config" "$tmp/new/.git/config"

    status running "Сохраняю копию текущей версии"
    save_current || die "Не удалось сохранить копию, ничего не менял"
    for _ in $(seq 10); do  # бот мог только что запуститься: даём ему время
        ! alive 2>/dev/null || { before=1; break; }
        sleep 3
    done

    status running "Устанавливаю $TARGET"
    if put_code "$tmp/new" && bash "$APP/deploy/install.sh"; then
        if healthy; then
            status done "Обновлено до ${TARGET#v}"
            tell "✅ Бот обновлён до версии ${TARGET#v}. Откройте /start"
            return
        fi
        # бот не работал и до обновления: возвращать нечего, но и успехом это не назвать
        if [ "$before" = 0 ]; then
            status failed "Версия ${TARGET#v} установлена, но бот не отвечает. Журнал: journalctl -u awg-bot"
            exit 1
        fi
    fi
    status running "Новая версия не запустилась, возвращаю прежнюю"
    if (roll_back); then
        status failed "Версия ${TARGET#v} не запустилась, оставил прежнюю"
        tell "❌ Обновление до ${TARGET#v} не получилось, вернул прежнюю версию. Журнал: /var/log/awg-bot-update.log"
    else
        status failed "Обновление не получилось, и прежнюю версию вернуть не удалось"
        tell "❌ Обновление сломалось. Выполните на сервере: bash /opt/awg-bot/update.sh --force"
    fi
    exit 1
}

main "$@"; exit
