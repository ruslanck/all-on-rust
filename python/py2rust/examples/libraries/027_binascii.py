# Py2Rust: пример 027 — binascii
# Поддерживается только показанное ограниченное подмножество API.

import binascii
# hexlify превращает байты в шестнадцатеричные цифры.
encoded = binascii.hexlify(b'AB')
print(encoded)
print(binascii.unhexlify(encoded))

# Ожидаемый вывод:
# b'4142'
# b'AB'
