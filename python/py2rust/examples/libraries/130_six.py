# six — обход пар ключ–значение
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# a 2
# b 3
# True False

from six import iteritems, string_types
# iteritems возвращает пары ключ и значение словаря.
for k, v in iteritems({'a': 2, 'b': 3}):
    print(k, v)
# string_types описывает поддерживаемый тип текстовых строк.
print(isinstance('a', string_types), isinstance(7, string_types))
