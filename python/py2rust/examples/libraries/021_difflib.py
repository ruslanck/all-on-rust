# Py2Rust: пример 021 — difflib
# Поддерживается только показанное ограниченное подмножество API.

from difflib import SequenceMatcher
# ratio измеряет сходство строк; autojunk отключён.
print(SequenceMatcher(None, 'abcd', 'abce', autojunk=False).ratio())

# Ожидаемый вывод:
# 0.75
