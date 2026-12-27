# Py2Rust: пример 047 — pathlib
# Поддерживается только показанное ограниченное подмножество API.

from pathlib import PurePosixPath
# Разбираем текстовый путь, не читая диск.
print(PurePosixPath('/docs/report.txt').name)
print(PurePosixPath('/docs/report.txt').suffix)

# Ожидаемый вывод:
# report.txt
# .txt
