# Проверяем активный локальный контекст asyncio, без сети или внешнего ввода.
import asyncio
from sniffio import current_async_library

async def probe() -> str:
    await asyncio.sleep(0)
    return current_async_library()

print(asyncio.run(probe()))  # asyncio
