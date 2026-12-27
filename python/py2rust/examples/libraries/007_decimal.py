# Py2Rust: пример 007 — decimal
# Поддерживается только показанное ограниченное подмножество API.

from decimal import Decimal
# as_tuple сохраняет знак, цифры и показатель степени.
print(Decimal('-12.50').as_tuple())

# Ожидаемый вывод:
# DecimalTuple(sign=1, digits=(1, 2, 5, 0), exponent=-2)
