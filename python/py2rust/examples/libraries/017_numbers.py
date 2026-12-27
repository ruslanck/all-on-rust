# Py2Rust: пример 017 — numbers
# Поддерживается только показанное ограниченное подмножество API.

from numbers import Integral
# Integral проверяет принадлежность к целочисленным типам.
print(isinstance(7, Integral))
print(isinstance(2.5, Integral))

# Ожидаемый вывод:
# True
# False
