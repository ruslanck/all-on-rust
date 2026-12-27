# Py2Rust: пример 043 — time
# Поддерживается только показанное ограниченное подмножество API.

import time
# Фиксированный Unix timestamp 0 относится к январю 1970 UTC.
stamp = time.gmtime(0)
print(stamp.tm_year)
print(stamp.tm_mon)

# Ожидаемый вывод:
# 1970
# 1
