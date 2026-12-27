# Py2Rust: пример 042 — calendar
# Поддерживается только показанное ограниченное подмножество API.

import calendar
# Проверяем високосный год и число дней февраля.
print(calendar.isleap(2024))
print(calendar.monthrange(2024, 2)[1])

# Ожидаемый вывод:
# True
# 29
