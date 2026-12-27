# Py2Rust: пример 020 — unicodedata
# Поддерживается только показанное ограниченное подмножество API.

import unicodedata
# NFC объединяет букву с комбинируемым знаком, где возможно.
print(unicodedata.normalize('NFC', 'e\u0301'))

# Ожидаемый вывод:
# é
