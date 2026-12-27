# Py2Rust: пример 059 — zlib
# Поддерживается только показанное ограниченное подмножество API.

import zlib
# Сжимаем и распаковываем байты в памяти; байты сжатия могут различаться.
packed = zlib.compress(b'hello')
print(zlib.decompress(packed))

# Ожидаемый вывод:
# b'hello'
