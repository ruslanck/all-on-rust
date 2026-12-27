# decorator — декоратор с управлением вызовом функции
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# caller 4 2
# target 5 2
# target 2 4
# 1

from decorator import decorator
# caller получает исходную функцию и её аргументы.
def caller(fn, x: int, y: int) -> int:
    print('caller', x, y)
    # Сначала изменяем первый аргумент, затем вызываем функцию ещё раз.
    if x == 0:
        return 0
    return fn(x + 1, y) + fn(y, x)

@decorator(caller)
def f(x: int, y: int) -> int:
    print('target', x, y)
    return x - y

print(f(4, 2))
