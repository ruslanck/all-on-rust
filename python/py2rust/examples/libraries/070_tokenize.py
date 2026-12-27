# Py2Rust: пример 070 — tokenize
# Поддерживается только показанное ограниченное подмножество API.

import tokenize
from io import StringIO
# Разбираем одну строку присваивания на типы токенов, без выполнения.
for token in tokenize.generate_tokens(StringIO('x=12\n').readline):
    print(tokenize.tok_name[token.type])

# Ожидаемый вывод:
# NAME
# OP
# NUMBER
# NEWLINE
# ENDMARKER
