# Trio: запуск одной типизированной корутины.
import trio

async def work(n: int) -> int:
    # Нативный Rust Future выполняет два нулевых checkpoint без таймера.
    await trio.sleep(0)
    await trio.sleep(0)
    return n + 2

# Передаём имя функции и литерал int, а не объект корутины.
print(trio.run(work, 3))
# Ожидается: 5
# Ограничение: только последовательная типизированная корутина,
# sleep(0), без nursery, сети и обычных таймеров.
