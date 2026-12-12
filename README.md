# awg-bot

Telegram-бот поверх `/root/awg/manage_amneziawg.sh`.

- Настройки и секреты: `/etc/awg-bot/env` (600, root). После правки: `systemctl restart awg-bot`.
- Установка и обновление: `bash deploy/install.sh`
- Тесты: `./venv/bin/python -m pytest -q`
- Журнал службы: `journalctl -u awg-bot`; действия админов: таблица `audit` в `/var/lib/awg-bot/bot.sqlite`
- Новая функция: файл в `bot/modules/` с `router` и `MENU`.

Готово: этапы 1 (просмотр) и 2 (управление).
Дальше: этап 3 (бэкапы, уведомления), этап 4 (графики, лимиты, временное отключение).
