# Py2Rust: пример 009 — heapq
# Поддерживается только показанное ограниченное подмножество API.

import heapq
# Куча хранит минимальный элемент на вершине.
heap = [6]
heapq.heappush(heap, 2)
heapq.heappush(heap, 4)
# Извлекаем два наименьших значения.
print(heapq.heappop(heap))
print(heapq.heappop(heap))

# Ожидаемый вывод:
# 2
# 4
