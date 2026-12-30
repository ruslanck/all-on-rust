# MultiDict хранит несколько значений с одинаковым ключом.
# Py2Rust реализует только локальный getlist для литеральных строковых ключей и целых.
from werkzeug.datastructures import MultiDict

print(MultiDict([("item", 1), ("other", 9), ("item", 3)]).getlist("item"))
print(MultiDict([("item", 7)]).getlist("missing"))
# Результат:
# [1, 3]
# []
