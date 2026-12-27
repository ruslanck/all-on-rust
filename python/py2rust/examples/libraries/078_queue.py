# Py2Rust: пример 078 — queue
# Поддерживается только показанное ограниченное подмножество API.

from queue import SimpleQueue
# Очередь выдаёт числа в порядке поступления; потоки не используются.
items = SimpleQueue()
items.put(10)
items.put(20)
print(items.get_nowait())
print(items.get_nowait())
print(items.empty())

# Ожидаемый вывод:
# 10
# 20
# True
