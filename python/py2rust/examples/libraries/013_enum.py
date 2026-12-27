# Py2Rust: пример 013 — enum
# Поддерживается только показанное ограниченное подмножество API.

from enum import IntEnum
# Объявляем именованные целочисленные константы.
class Status(IntEnum):
    READY = 1
    DONE = 2
# Имя и значение выбранного члена.
print(Status.DONE.name)
print(Status.DONE.value)

# Ожидаемый вывод:
# DONE
# 2
