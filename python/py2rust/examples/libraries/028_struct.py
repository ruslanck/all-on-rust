# Py2Rust: пример 028 — struct
# Поддерживается только показанное ограниченное подмножество API.

import struct
# >I — 32-битное беззнаковое big-endian число.
packed = struct.pack('>I', 256)
print(packed)
print(struct.unpack('>I', packed))

# Ожидаемый вывод:
# b'\x00\x00\x01\x00'
# (256,)
