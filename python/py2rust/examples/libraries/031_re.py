# Py2Rust: пример 031 — re
# Поддерживается только показанное ограниченное подмножество API.

import re
# fullmatch проверяет совпадение со всей строкой.
print(re.fullmatch('[0-9]+', '123') is not None)
print(re.fullmatch('[0-9]+', 'a123') is not None)

# Ожидаемый вывод:
# True
# False
