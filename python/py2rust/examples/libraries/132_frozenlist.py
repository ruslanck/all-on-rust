# frozenlist — замораживание списка
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# True 3 3

from frozenlist import FrozenList
# Пока не заморожен, добавляем целое число.
a = FrozenList([1, 2])
a.append(3)
# После freeze список только читается.
a.freeze()
print(a.frozen, len(a), a[-1])
