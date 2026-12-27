# Py2Rust: пример 048 — posixpath
# Поддерживается только показанное ограниченное подмножество API.

import posixpath
# Соединяем части POSIX-пути и получаем его имя.
path = posixpath.join('docs', 'report.txt')
print(path)
print(posixpath.basename(path))

# Ожидаемый вывод:
# docs/report.txt
# report.txt
