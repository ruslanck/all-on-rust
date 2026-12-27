# Py2Rust: пример 016 — types
# Поддерживается только показанное ограниченное подмножество API.

from types import SimpleNamespace
# Пространство имён содержит именованные целочисленные поля.
settings = SimpleNamespace(width=800, height=600)
print(settings.width)
print(settings.height)

# Ожидаемый вывод:
# 800
# 600
