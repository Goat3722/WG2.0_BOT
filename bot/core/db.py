import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS admins (id INTEGER PRIMARY KEY, added_at INTEGER);
CREATE TABLE IF NOT EXISTS audit (ts INTEGER, user_id INTEGER, action TEXT, target TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS refs (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS doomed (chat_id INTEGER, message_id INTEGER, delete_at INTEGER);
"""


class DB:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, isolation_level=None)
        self.conn.executescript(SCHEMA)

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
