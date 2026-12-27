# Py2Rust: пример 050 — graphlib
# Поддерживается только показанное ограниченное подмножество API.

from graphlib import TopologicalSorter
# Сортируем задачи по зависимостям: сначала prepare, потом translate и run.
print(tuple(TopologicalSorter({'prepare': [], 'translate': ['prepare'], 'run': ['translate']}).static_order()))

# Ожидаемый вывод:
# ('prepare', 'translate', 'run')
