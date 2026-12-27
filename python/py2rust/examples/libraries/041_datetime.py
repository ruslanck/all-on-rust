# Py2Rust: пример 041 — datetime
# Поддерживается только показанное ограниченное подмножество API.

from datetime import date
# Разбираем фиксированную ISO-дату и сразу форматируем.
print(date.fromisoformat('2024-02-29').isoformat())

# Ожидаемый вывод:
# 2024-02-29
