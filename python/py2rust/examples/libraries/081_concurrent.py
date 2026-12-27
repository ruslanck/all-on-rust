# Py2Rust: пример 081 — concurrent
# Поддерживается только показанное ограниченное подмножество API.

from concurrent.futures import Future
# Устанавливаем готовый результат и читаем его; исполнителя нет.
future = Future()
future.set_result(42)
print(future.result())

# Ожидаемый вывод:
# 42
