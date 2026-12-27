# typing_extensions — основа и аргументы типа list[int]
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# True True

from typing_extensions import get_origin, get_args
# get_origin извлекает тип списка, get_args — его параметр.
o = get_origin(list[int])
a = get_args(list[int])
# Проверяем, что список содержит int по аннотации.
print(o is list, a[0] == int)
