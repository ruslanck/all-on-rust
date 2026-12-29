# AnyIO: запуск одной типизированной корутины на backend asyncio.
import anyio

async def work(n: int) -> int:
    # Нативный Rust Future выполняет два нулевых checkpoint без таймера.
    await anyio.sleep(0)
    await anyio.sleep(0)
    return n + 2

# Передаём имя функции и литерал int, а не объект корутины.
print(anyio.run(work, 3, backend="asyncio"))
# Ожидается: 5
# Ограничение: только последовательная типизированная корутина,
# sleep(0), backend asyncio; без TaskGroup, сети и обычных таймеров.
