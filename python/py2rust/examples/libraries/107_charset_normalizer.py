# charset_normalizer — определение кодировки ASCII
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# ascii

# Ограниченный распознаватель ASCII/UTF-8, не универсальная эвристика.

from charset_normalizer import from_bytes
# Передаём небольшую строку байтов; best().encoding — имя кодировки.
print(from_bytes(b'Hello, world!').best().encoding)
