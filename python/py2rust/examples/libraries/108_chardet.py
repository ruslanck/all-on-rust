# chardet — определение кодировки и MIME
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# ascii
# 1.0 text/plain

# Только проверенные ASCII-байты.

from chardet import detect
# Читаем разрешённые поля результата непосредственно из detect.
print(detect(b'Hello, world!')['encoding'])
print(detect(b'hello')['confidence'], detect(b'hello')['mime_type'])
