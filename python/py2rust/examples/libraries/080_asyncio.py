# Py2Rust: пример 080 — asyncio
# Поддерживается только показанное ограниченное подмножество API.

import asyncio
# Одна асинхронная функция; sleep(0) не создаёт задержку.
async def double(value: int) -> int:
    await asyncio.sleep(0)
    return value * 2
print(asyncio.run(double(5)))

# Ожидаемый вывод:
# 10
