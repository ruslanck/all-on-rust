# Py2Rust: пример 058 — gzip
# Поддерживается только показанное ограниченное подмножество API.

import gzip
# Готовый небольшой gzip-поток содержит hello; файлов нет.
packed = b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\x03\xcbH\xcd\xc9\xc9\x07\x00\x86\xa6\x106\x05\x00\x00\x00'
print(gzip.decompress(packed))

# Ожидаемый вывод:
# b'hello'
