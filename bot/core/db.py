import sqlite3
import time
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS admins (id INTEGER PRIMARY KEY, added_at INTEGER);
CREATE TABLE IF NOT EXISTS audit (ts INTEGER, user_id INTEGER, action TEXT, target TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS refs (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS usage (name TEXT, day TEXT, rx INTEGER, tx INTEGER, online INTEGER, PRIMARY KEY (name, day));
CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, rx INTEGER, tx INTEGER);
CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, limit_bytes INTEGER DEFAULT 0, blocked TEXT DEFAULT '', last_seen INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS doomed (chat_id INTEGER, message_id INTEGER, delete_at INTEGER);
"""


# Изменения уже существующих таблиц — только сюда, по порядку и ничего не удаляя из списка:
# так база любой старой версии открывается любой новой. Новые таблицы достаточно добавить в SCHEMA.
MIGRATIONS: tuple[str, ...] = ()


class DB:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, isolation_level=None)
        self.conn.executescript(SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        done = self.conn.execute("PRAGMA user_version").fetchone()[0]
        for number, sql in enumerate(MIGRATIONS[done:], done + 1):
            self.conn.executescript(f"BEGIN; {sql}; PRAGMA user_version = {number}; COMMIT;")

    @contextmanager
    def batch(self):
        """Много записей одной транзакцией: один fsync вместо сотен. Внутри нельзя делать await."""
        self.conn.execute("BEGIN")
        try:
            yield
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")

    def prune(self, now: float, days: int = 180) -> None:
        self.conn.execute("DELETE FROM audit WHERE ts < ?", (int(now) - days * 86400,))

    def count_actions(self, since: int) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM audit WHERE ts >= ?", (since,)).fetchone()[0]

    def admins(self) -> list[int]:
        return [r[0] for r in self.conn.execute("SELECT id FROM admins ORDER BY added_at")]

    def add_admin(self, uid: int) -> None:
        self.conn.execute("INSERT OR IGNORE INTO admins VALUES (?, ?)", (uid, int(time.time())))

    def del_admin(self, uid: int) -> bool:
        return self.conn.execute("DELETE FROM admins WHERE id = ?", (uid,)).rowcount > 0

    def log(self, user_id: int, action: str, target: str = "", result: str = "ok") -> None:
        self.conn.execute("INSERT INTO audit VALUES (?, ?, ?, ?, ?)",
                          (int(time.time()), user_id, action, target, result))

    # Имя клиента до 63 символов не влезает в callback_data (64 байта), поэтому кнопки несут id.
    def ref(self, name: str) -> int:
        self.conn.execute("INSERT OR IGNORE INTO refs (name) VALUES (?)", (name,))
        return self.conn.execute("SELECT id FROM refs WHERE name = ?", (name,)).fetchone()[0]

    def name_of(self, ref: int) -> str | None:
        row = self.conn.execute("SELECT name FROM refs WHERE id = ?", (ref,)).fetchone()
        return row[0] if row else None

    def doom(self, chat_id: int, message_id: int, delete_at: int) -> None:
        self.conn.execute("INSERT INTO doomed VALUES (?, ?, ?)", (chat_id, message_id, delete_at))

    def due(self, now: int) -> list[tuple[int, int]]:
        return list(self.conn.execute(
            "SELECT chat_id, message_id FROM doomed WHERE delete_at <= ?", (now,)))

    def forget(self, chat_id: int, message_id: int) -> None:
        self.conn.execute("DELETE FROM doomed WHERE chat_id = ? AND message_id = ?",
                          (chat_id, message_id))

    def get(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set(self, key: str, value: str | None) -> None:
        if value is None:
            self.conn.execute("DELETE FROM state WHERE key = ?", (key,))
        else:
            self.conn.execute("INSERT OR REPLACE INTO state VALUES (?, ?)", (key, value))

    # --- учёт трафика и времени ---
    def sample(self, name: str, rx: int, tx: int, online: bool, last: int, day: str, step: int) -> None:
        row = self.conn.execute("SELECT rx, tx FROM counters WHERE name = ?", (name,)).fetchone()
        if row:  # после перезапуска VPN счётчики начинаются с нуля
            drx = rx - row[0] if rx >= row[0] else rx
            dtx = tx - row[1] if tx >= row[1] else tx
        else:
            drx, dtx = rx, tx
        self.conn.execute("INSERT OR REPLACE INTO counters VALUES (?, ?, ?)", (name, rx, tx))
        self.conn.execute(
            "INSERT INTO usage VALUES (?, ?, ?, ?, ?) ON CONFLICT(name, day) DO UPDATE SET "
            "rx = rx + excluded.rx, tx = tx + excluded.tx, online = online + excluded.online",
            (name, day, drx, dtx, step if online else 0))
        self.conn.execute("INSERT OR IGNORE INTO meta (name) VALUES (?)", (name,))
        if last:
            self.conn.execute("UPDATE meta SET last_seen = MAX(last_seen, ?) WHERE name = ?", (last, name))

    def totals(self, since: str) -> dict:
        """имя -> (rx, tx, секунд онлайн) начиная с дня since."""
        return {r[0]: r[1:] for r in self.conn.execute(
            "SELECT name, SUM(rx), SUM(tx), SUM(online) FROM usage WHERE day >= ? GROUP BY name", (since,))}

    def history(self, since: str, name: str | None = None) -> dict:
        where, args = ("AND name = ?", (since, name)) if name else ("", (since,))
        return {r[0]: r[1:] for r in self.conn.execute(
            f"SELECT day, SUM(rx), SUM(tx), SUM(online) FROM usage WHERE day >= ? {where} GROUP BY day", args)}

    def meta(self, name: str) -> dict:
        row = self.conn.execute("SELECT limit_bytes, blocked, last_seen FROM meta WHERE name = ?",
                                (name,)).fetchone() or (0, "", 0)
        return {"limit_bytes": row[0], "blocked": row[1], "last_seen": row[2]}

    def metas(self) -> dict:
        return {r[0]: {"limit_bytes": r[1], "blocked": r[2], "last_seen": r[3]}
                for r in self.conn.execute("SELECT name, limit_bytes, blocked, last_seen FROM meta")}

    def set_meta(self, name: str, **values) -> None:
        self.conn.execute("INSERT OR IGNORE INTO meta (name) VALUES (?)", (name,))
        for key, value in values.items():
            assert key in ("limit_bytes", "blocked")
            self.conn.execute(f"UPDATE meta SET {key} = ? WHERE name = ?", (value, name))

    def drop_client(self, name: str) -> None:
        for table in ("usage", "counters", "meta"):
            self.conn.execute(f"DELETE FROM {table} WHERE name = ?", (name,))

    def rename_client(self, old: str, new: str) -> None:
        self.drop_client(new)
        for table in ("usage", "counters", "meta"):
            self.conn.execute(f"UPDATE {table} SET name = ? WHERE name = ?", (new, old))

    def journal(self, limit: int = 50) -> list:
        return list(self.conn.execute(
            "SELECT ts, user_id, action, target, result FROM audit ORDER BY rowid DESC LIMIT ?", (limit,)))
