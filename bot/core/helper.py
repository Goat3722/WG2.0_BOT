import asyncio
import json


class HelperError(Exception):
    pass


class Helper:
    def __init__(self, command: tuple):
        self.command = command
        self.lock = asyncio.Lock()  # изменяющие команды строго по очереди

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
        data = await self._exec(*args)
        if isinstance(data, dict) and data.get("ok") is False and "results" not in data:
            raise HelperError(str(data.get("error", "ошибка")))
        return data

    async def change(self, *args: str):
        async with self.lock:
            return await self.query(*args)

    async def set_password(self, password: str) -> None:
        # через stdin, чтобы пароль не попал в список процессов и журнал sudo
        async with self.lock:
            data = await self._exec("set-password", stdin=password + "\n")
        if not data.get("ok"):
            raise HelperError(str(data.get("error", "ошибка")))
