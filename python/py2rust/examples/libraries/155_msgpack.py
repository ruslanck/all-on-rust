# msgpack: пример поддерживаемого API Py2Rust.
# Скалярные строки, байты и целые, не произвольные объекты.
import msgpack
# Упаковываем строку в бинарный формат MessagePack.
print(msgpack.packb('abc') == b'\xa3abc')
# Декодируем целое 128 из известного бинарного представления.
print(msgpack.unpackb(b'\xcc\x80'))

# Ожидаемый вывод:
# True
# 128
