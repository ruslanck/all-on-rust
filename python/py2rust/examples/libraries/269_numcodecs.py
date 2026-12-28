from numcodecs import Zlib

# Кодируем байты в совместимый поток zlib.
raw = b'hello hello'
wire = Zlib(level=1).encode(raw)

# Проверяем восстановленные данные, а не размер сжатого потока.
print(Zlib(level=1).decode(wire) == raw)
