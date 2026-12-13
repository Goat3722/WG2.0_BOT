# awg-bot

Telegram-бот и мини-приложение поверх `/root/awg/manage_amneziawg.sh` (AmneziaWG).

- Настройки и секреты: `/etc/awg-bot/env` (600, root). После правки: `systemctl restart awg-bot`.
- Установка и обновление на этом сервере: `bash deploy/install.sh`
- Тесты: `./venv/bin/python -m pytest -q`
- Журнал службы: `journalctl -u awg-bot`
- Новая функция бота: файл в `bot/modules/` с `router`, `MENU` и при необходимости `background`.

## Установка из GitHub

На чистой Ubuntu 24.04 (KVM) под root:

    apt update && apt install -y git
    git clone https://github.com/Goat3722/WG2.0_BOT.git
    bash WG2.0_BOT/install.sh

Мастер задаст только четыре вопроса: токен бота, ваш Telegram ID, домен (можно пропустить) и пароль бэкапа.
Порт VPN, протокол, подсеть и порт SSH он определит сам. Задать их вручную: `export ADVANCED=1` перед установкой.
Обновление установленного так бота:

    bash /opt/awg-bot/update.sh

## Новый сервер

Нужна чистая Ubuntu 24.04 (KVM). Скопируйте файл на сервер и запустите:

    bash vpn-restore-ДАТА.sh        # мой бэкап: спросит пароль, вернёт ключи и клиентов
    bash vpn-bot-install-ДАТА.sh    # чистая установка (можно отдать другу)

Мастер задаст вопросы и установит всё сам, включая две перезагрузки.
Чтобы клиенты не получали новые конфиги после переноса, сохраните тот же домен и переведите его DNS
на новый сервер. Старый сервер после этого выключите.

## Мини-приложение
Исходники в `frontend/` (React 19, Tailwind 4), готовая сборка в `webapp/` лежит в репозитории, серверу Node не нужен.
Пересобрать после правок (Node 24): `cd frontend && npm ci && npm run build`.
Стекло: [liquid-glass](https://github.com/bilalgursen/liquid-glass) (MIT), файлы в `frontend/src/components/liquid-glass` не меняются.
Маршруты берутся из [iplist.opencck.org](https://iplist.opencck.org) ([rekryt/iplist](https://github.com/rekryt/iplist), MIT).

## Как что устроено
- Root-действия только через `helper/awgbot-helper`.
- Отключение клиента и лимиты: таблица nftables `inet awgbot`, конфиги и ключи не меняются.
- Мини-приложение: aiohttp на 127.0.0.1:8080, HTTPS даёт Caddy.
