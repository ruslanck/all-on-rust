# Py2Rust: пример 011 — functools
# Поддерживается только показанное ограниченное подмножество API.

from functools import reduce
# Функция получает накопленную сумму и очередное число.
def accumulate(total: int, value: int) -> int:
    return total + value
# Начинаем суммирование с нуля.
print(reduce(accumulate, [2, 3, 5], 0))

# Ожидаемый вывод:
# 10
