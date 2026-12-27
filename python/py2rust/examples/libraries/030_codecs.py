# Py2Rust: пример 030 — codecs
# Поддерживается только показанное ограниченное подмножество API.

import codecs
# Строгое декодирование UTF-8 без замены ошибочных байтов.
print(codecs.decode(b'caf\xc3\xa9', 'utf-8', 'strict'))

# Ожидаемый вывод:
# café
