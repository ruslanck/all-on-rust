# Py2Rust: пример 052 — io
# Поддерживается только показанное ограниченное подмножество API.

from io import BytesIO
# Поток байтов в памяти; read двигает курсор, tell показывает его позицию.
stream = BytesIO(b'ABCDE')
print(stream.read(2))
print(stream.tell())
stream.seek(0)
print(stream.read(1))

# Ожидаемый вывод:
# b'AB'
# 2
# b'A'
