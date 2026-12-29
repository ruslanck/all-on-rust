# Один асинхронный обработчик сигнала с локальной заморозкой и отправкой.
import asyncio
from aiosignal import Signal

async def receiver(value: int) -> None:
    print(value)
    await asyncio.sleep(0)
    print(value + 1)

signal = Signal("demo")
signal.append(receiver)
print(len(signal), signal.frozen)
signal.freeze()
print(signal.frozen)
print(asyncio.run(signal.send(7)))
