# jsonpointer: пример поддерживаемого API Py2Rust.
# Литеральные JSON-деревья и пути.
from jsonpointer import resolve_pointer
# Путь /items/1/name выбирает поле второго элемента массива.
print(resolve_pointer({'items':[{'name':'one'},{'name':'two'}]}, '/items/1/name'))

# Ожидаемый вывод:
# two
