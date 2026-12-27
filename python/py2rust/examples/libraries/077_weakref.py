# Py2Rust: пример 077 — weakref
# Поддерживается только показанное ограниченное подмножество API.

from weakref import ref
from array import array
# Слабая ссылка на массив не удерживает его после удаления.
values = array('B')
pointer = ref(values)
print(pointer() is values)
del values
print(pointer() is None)

# Ожидаемый вывод:
# True
# True
