# Py2Rust: пример 024 — json
# Поддерживается только показанное ограниченное подмножество API.

import json
# Сериализация значения; ensure_ascii=False сохраняет Unicode.
print(json.dumps('Привет', ensure_ascii=False))
print(json.dumps([1, 2, 3]))

# Ожидаемый вывод:
# "Привет"
# [1, 2, 3]
