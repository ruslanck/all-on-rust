# Py2Rust: пример 068 — inspect
# Поддерживается только показанное ограниченное подмножество API.

from inspect import signature
# Объявляем типизированную функцию; signature её не вызывает.
def double(value: int) -> int:
    return value * 2
print(str(signature(double)))

# Ожидаемый вывод:
# (value: int) -> int
