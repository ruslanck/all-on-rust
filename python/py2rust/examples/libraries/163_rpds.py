# rpds: пример поддерживаемого API Py2Rust.
# Нативная иммутабельная карта str→int; не полная реализация HamT.
from rpds import HashTrieMap
# Создаём неизменяемое отображение.
a = HashTrieMap({'x':1})
# insert создаёт новое отображение, не меняя исходное.
b = a.insert('x', 9)
print(a['x'], b['x'], len(b))

# Ожидаемый вывод:
# 1 9 1
