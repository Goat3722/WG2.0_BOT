import asyncio
import json
import time

# Каждое чтение — это отдельный запуск sudo, поэтому ответы живут несколько секунд
TTL = {"list": 10, "stats": 5, "info": 30, "check": 60}
STALE = {"check": 600}  # медленная проверка: отдаём прежнее и обновляем в фоне


class HelperError(Exception):
    pass


class Helper:
    def __init__(self, command: tuple):
        self.command = command
        self.lock = asyncio.Lock()  # изменяющие команды строго по очереди
        self.cache: dict = {}
        self.pending: dict = {}
        self.generation = 0

    async def _exec(self, *args: str, stdin: str | None = None):
        proc = await asyncio.create_subprocess_exec(
            *self.command, *args, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        out, _ = await proc.communicate(stdin.encode() if stdin else b"")
        try:
            return json.loads(out)
        except ValueError:
            raise HelperError(f"helper не вернул ответ (код {proc.returncode})") from None

    async def query(self, *args: str):
        if len(args) != 1 or args[0] not in TTL:
            return await self._fresh(*args)
        command = args[0]
        hit = self.cache.get(command)
        age = time.monotonic() - hit[0] if hit else None
        if hit and age < TTL[command]:
            return hit[1]
        task = self.pending.get(command)
        if not task:
            task = self.pending[command] = asyncio.create_task(self._load(command))
            task.add_done_callback(lambda t: t.cancelled() or t.exception())
        if hit and age < STALE.get(command, 0):
            return hit[1]
        return await asyncio.shield(task)

    async def _load(self, command: str):
        generation = self.generation
        try:
            data = await self._fresh(command)
            if generation == self.generation:  # пока читали, ничего не меняли
                self.cache[command] = (time.monotonic(), data)
            return data
        finally:
            if generation == self.generation:
                self.pending.pop(command, None)

    def forget(self) -> None:
        self.generation += 1
        self.cache.clear()
        self.pending.clear()

    async def _fresh(self, *args: str):
        data = await self._exec(*args)
        if isinstance(data, dict) and data.get("ok") is False and "results" not in data:
            raise HelperError(str(data.get("error", "ошибка")))
        return data

    async def change(self, *args: str):
        async with self.lock:
            try:
                return await self._fresh(*args)
            finally:
                self.forget()

    async def set_password(self, password: str) -> None:
        # через stdin, чтобы пароль не попал в список процессов и журнал sudo
        async with self.lock:
            data = await self._exec("set-password", stdin=password + "\n")
        if not data.get("ok"):
            raise HelperError(str(data.get("error", "ошибка")))
