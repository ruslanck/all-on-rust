# Py2Rust: пример 033 — shlex
# Поддерживается только показанное ограниченное подмножество API.

import shlex
# Разбираем текст на аргументы с учётом кавычек, без исполнения.
print(shlex.split('say "hello world"', comments=False, posix=True))

# Ожидаемый вывод:
# ['say', 'hello world']
