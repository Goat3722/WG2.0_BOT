"""Состояние HTTPS-сертификата панели. Получает и продлевает его Caddy сам, здесь только проверка."""
import asyncio
import ssl


async def expires_at(domain: str, host: str = "127.0.0.1", port: int = 443) -> int | None:
    """Срок сертификата, который сервер отдаёт по домену, или None, если действующего нет."""
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(
            host, port, ssl=ssl.create_default_context(), server_hostname=domain), 5)
    except (OSError, TimeoutError, ValueError):
        return None
    try:
        return int(ssl.cert_time_to_seconds(writer.get_extra_info("peercert")["notAfter"]))
    finally:
        writer.close()
