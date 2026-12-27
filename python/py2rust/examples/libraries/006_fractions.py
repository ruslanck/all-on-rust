# Py2Rust: пример 006 — fractions
# Поддерживается только показанное ограниченное подмножество API.

from fractions import Fraction
# Дробь 8/12 сокращается до 2/3; читаем два свойства.
print(Fraction(8, 12).numerator)
print(Fraction(8, 12).denominator)

# Ожидаемый вывод:
# 2
# 3
