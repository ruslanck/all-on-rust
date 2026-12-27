# Py2Rust: пример 026 — base64
# Поддерживается только показанное ограниченное подмножество API.

import base64
# Кодируем байты, затем декодируем со строгой проверкой.
encoded = base64.b64encode(b'hello')
print(encoded)
print(base64.b64decode(encoded, validate=True))

# Ожидаемый вывод:
# b'aGVsbG8='
# b'hello'
