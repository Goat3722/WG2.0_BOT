# awg-bot

Telegram-бот поверх `/root/awg/manage_amneziawg.sh`.

- Настройки и секреты: `/etc/awg-bot/env` (600, root). После правки: `systemctl restart awg-bot`.
- Установка и обновление: `bash deploy/install.sh`
- Тесты: `./venv/bin/python -m pytest -q`
- Журнал службы: `journalctl -u awg-bot`; действия админов: таблица `audit` в `/var/lib/awg-bot/bot.sqlite`
- Новая функция: файл в `bot/modules/` с `router` и `MENU`.

Готово: этапы 1 (просмотр), 2 (управление), 3 (бэкапы, уведомления).
Дальше: этап 4 (графики, лимиты, временное отключение).

## Бэкап
Приходит владельцу ежедневно после `BACKUP_HOUR` и по кнопке, зашифрован на `BACKUP_AGE_RECIPIENT`.
Восстановление (через бота намеренно не делается):

    age -d -i awg-backup.key awg_backup_….tar.gz.age > awg_backup.tar.gz   # на своём компьютере
    scp awg_backup.tar.gz root@СЕРВЕР:/root/awg/backups/
    bash /root/awg/manage_amneziawg.sh restore /root/awg/backups/awg_backup.tar.gz   # на сервере
