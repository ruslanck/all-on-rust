"""Small numerical report for testing Py2Rust."""
import math


def sum_of_squares(n: int) -> int:
    total = 0
    for value in range(1, n + 1):
        total += value * value
    return total


count: int = 5
total = sum_of_squares(count)
if total > 50:
    print(f"Сумма квадратов от 1 до {count}: {total}")
else:
    print("Сумма не больше 50")

print("Корень из 144:", math.isqrt(144))
print("-7 // 3 =", -7 // 3, "; -7 % 3 =", -7 % 3)
