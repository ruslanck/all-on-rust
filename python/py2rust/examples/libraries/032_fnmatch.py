# Py2Rust: пример 032 — fnmatch
# Поддерживается только показанное ограниченное подмножество API.

import fnmatch
# Сравниваем имена с шаблоном, учитывая регистр.
print(fnmatch.fnmatchcase('notes.txt', '*.txt'))
print(fnmatch.fnmatchcase('notes.TXT', '*.txt'))

# Ожидаемый вывод:
# True
# False
