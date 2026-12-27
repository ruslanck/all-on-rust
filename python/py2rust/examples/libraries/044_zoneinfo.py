# Py2Rust: пример 044 — zoneinfo
# Поддерживается только показанное ограниченное подмножество API.

from zoneinfo import ZoneInfo
from datetime import datetime
# UTC имеет нулевое смещение в секундах.
print(ZoneInfo('UTC').utcoffset(datetime(2024, 1, 1)).total_seconds())

# Ожидаемый вывод:
# 0.0
