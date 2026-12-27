# Py2Rust: пример 025 — csv
# Поддерживается только показанное ограниченное подмножество API.

import csv
# Разбираем строки CSV в таблицу, не открывая файл.
for row in csv.reader(['name,score', 'Ada,10']):
    print(row[0], row[1])

# Ожидаемый вывод:
# name score
# Ada 10
