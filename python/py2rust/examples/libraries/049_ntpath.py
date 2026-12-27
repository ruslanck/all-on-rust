# Py2Rust: пример 049 — ntpath
# Поддерживается только показанное ограниченное подмножество API.

import ntpath
# Разбираем текст Windows-пути; диск не открывается.
print(ntpath.basename('C:\\docs\\report.txt'))

# Ожидаемый вывод:
# report.txt
