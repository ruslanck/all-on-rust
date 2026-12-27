# tabulate — текстовая таблица
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# Alice  A
# Bob    Long name

from tabulate import tabulate
# В таблице две строки и два столбца, строки выравниваются пробелами.
print(tabulate([['Alice', 'A'], ['Bob', 'Long name']], tablefmt='plain'))
