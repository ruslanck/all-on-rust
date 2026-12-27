# Py2Rust: пример 010 — itertools
# Поддерживается только показанное ограниченное подмножество API.

import itertools
# repeat даёт пять семёрок, islice берёт только первые две.
for item in itertools.islice(itertools.repeat(7, 5), 2):
    print(item)

# Ожидаемый вывод:
# 7
# 7
