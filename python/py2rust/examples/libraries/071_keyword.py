# Py2Rust: пример 071 — keyword
# Поддерживается только показанное ограниченное подмножество API.

import keyword
# Проверяем зарезервированные и мягкие ключевые слова.
print(keyword.iskeyword('class'))
print(keyword.iskeyword('hello'))
print(keyword.issoftkeyword('match'))

# Ожидаемый вывод:
# True
# False
# True
