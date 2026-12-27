# Py2Rust: пример 014 — dataclasses
# Поддерживается только показанное ограниченное подмножество API.

from dataclasses import dataclass
# Декоратор создаёт конструктор для обязательных полей.
@dataclass
class Point:
    x: int
    y: int
point = Point(3, 8)
# Читаем поля объекта.
print(point.x)
print(point.y)

# Ожидаемый вывод:
# 3
# 8
