# pyrsistent — неизменяемый вектор
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# pvector([1, 2]) pvector([1, 2, 3]) 3 3

from pyrsistent import pvector
# append создаёт новый вектор; исходный не изменяется.
x = pvector([1, 2])
y = x.append(3)
print(x, y, len(y), y[-1])
