# structlog — логирование как возвращаемое значение
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# hello

from structlog import ReturnLogger
# ReturnLogger не записывает лог в файл, а возвращает сообщение.
v = ReturnLogger().info('hello')
print(v)
