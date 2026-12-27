# wrapt — доступ к обёрнутому значению
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# True
# Привет

from wrapt import ObjectProxy
# Прокси оборачивает значение, .__wrapped__ возвращает исходный объект.
print(ObjectProxy(True).__wrapped__)
print(ObjectProxy('Привет').__wrapped__)
