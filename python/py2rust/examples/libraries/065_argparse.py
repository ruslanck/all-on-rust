# Py2Rust: пример 065 — argparse
# Поддерживается только показанное ограниченное подмножество API.

import argparse
# Нативному бинарнику передайте имя исходного .py первым аргументом.
# Один обязательный позиционный аргумент.
parser = argparse.ArgumentParser(prog='demo')
parser.add_argument('name')
print(parser.parse_args().name)

# Ожидаемый вывод:
# Ada
