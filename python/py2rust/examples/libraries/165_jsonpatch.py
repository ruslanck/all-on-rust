# jsonpatch: пример поддерживаемого API Py2Rust.
# Ограничены add/remove/replace для литеральных данных.
from jsonpatch import apply_patch
# Создаём исходный список.
values = [2,4,8]
# Меняем элемент по индексу 1 в копии, без изменения исходника.
changed = apply_patch(values, [{'op':'replace','path':'/1','value':9}])
print(values, changed)

# Ожидаемый вывод:
# [2, 4, 8] [2, 9, 8]
