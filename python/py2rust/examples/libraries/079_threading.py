# Py2Rust: пример 079 — threading
# Поддерживается только показанное ограниченное подмножество API.

from threading import Event
# Event хранит флаг, который можно установить и снять; потоков нет.
ready = Event()
print(ready.is_set())
ready.set()
print(ready.is_set())
ready.clear()
print(ready.is_set())

# Ожидаемый вывод:
# False
# True
# False
