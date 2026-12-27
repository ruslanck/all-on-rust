# Py2Rust: пример 029 — array
# Поддерживается только показанное ограниченное подмножество API.

from array import array
# B — массив байтов от 0 до 255.
values = array('B')
values.append(65)
values.append(66)
# Получаем байтовую строку из массива.
print(values.tobytes())

# Ожидаемый вывод:
# b'AB'
