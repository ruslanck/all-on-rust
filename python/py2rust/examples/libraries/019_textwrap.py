# Py2Rust: пример 019 — textwrap
# Поддерживается только показанное ограниченное подмножество API.

import textwrap
# dedent убирает одинаковый отступ у строк.
print(textwrap.dedent('    alpha\n    beta'))

# Ожидаемый вывод:
# alpha
# beta
