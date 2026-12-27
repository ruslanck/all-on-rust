# Py2Rust: пример 067 — contextlib
# Поддерживается только показанное ограниченное подмножество API.

from contextlib import nullcontext
# nullcontext возвращает значение без дополнительных действий.
with nullcontext(42) as value:
    print(value)

# Ожидаемый вывод:
# 42
