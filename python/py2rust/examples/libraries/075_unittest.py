# Py2Rust: пример 075 — unittest
# Поддерживается только показанное ограниченное подмножество API.

import unittest
# assertEqual сравнивает значения; успешная проверка не останавливает программу.
unittest.TestCase().assertEqual(2 + 3, 5)
print('OK')

# Ожидаемый вывод:
# OK
