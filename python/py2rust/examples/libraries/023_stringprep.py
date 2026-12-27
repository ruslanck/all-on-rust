# Py2Rust: пример 023 — stringprep
# Поддерживается только показанное ограниченное подмножество API.

import stringprep
# Таблица A.1 отмечает неназначенные символы Unicode 3.2.
print(stringprep.in_table_a1('A'))
print(stringprep.in_table_a1('\u0221'))

# Ожидаемый вывод:
# False
# True
