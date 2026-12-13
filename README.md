# awg-bot

Telegram-бот и мини-приложение поверх `/root/awg/manage_amneziawg.sh` (AmneziaWG).

- Настройки и секреты: `/etc/awg-bot/env` (600, root). После правки: `systemctl restart awg-bot`.
- Установка и обновление на этом сервере: `bash deploy/install.sh`
- Тесты: `./venv/bin/python -m pytest -q`
- Журнал службы: `journalctl -u awg-bot`
- Новая функция бота: файл в `bot/modules/` с `router`, `MENU` и при необходимости `background`.

## Установка из GitHub

Репозиторий приватный, поэтому серверу нужен свой ключ. На чистой Ubuntu 24.04 под root:

    apt update && apt install -y git
    ssh-keygen -t ed25519 -N '' -f /root/.ssh/github_wgbot
    cat /root/.ssh/github_wgbot.pub

Добавьте строку в репозитории: Settings, Deploy keys, Add deploy key (без «Allow write access»). Затем:

    git clone -c core.sshCommand='ssh -i /root/.ssh/github_wgbot' git@github.com:Goat3722/WG2.0_BOT.git
    bash WG2.0_BOT/install.sh

Отпечаток github.com при первом подключении: `SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU`.

Обновление установленного так бота:

    bash /opt/awg-bot/update.sh

## Новый сервер

Нужна чистая Ubuntu 24.04 (KVM). Скопируйте файл на сервер и запустите:

    bash vpn-restore-ДАТА.sh        # мой бэкап: спросит пароль, вернёт ключи и клиентов
    bash vpn-bot-install-ДАТА.sh    # чистая установка (можно отдать другу)

Мастер задаст вопросы и установит всё сам, включая две перезагрузки.
Чтобы клиенты не получали новые конфиги после переноса, сохраните тот же домен и переведите его DNS
на новый сервер. Старый сервер после этого выключите.

## Как что устроено
- Root-действия только через `helper/awgbot-helper`.
- Отключение клиента и лимиты: таблица nftables `inet awgbot`, конфиги и ключи не меняются.
- Мини-приложение: aiohttp на 127.0.0.1:8080, HTTPS даёт Caddy.
