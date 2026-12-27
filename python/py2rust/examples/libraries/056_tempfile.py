# Py2Rust: пример 056 — tempfile
# Поддерживается только показанное ограниченное подмножество API.

from tempfile import TemporaryDirectory
# Пустой временный каталог создаётся и удаляется автоматически.
with TemporaryDirectory() as folder:
    print(bool(folder))

# Ожидаемый вывод:
# True
