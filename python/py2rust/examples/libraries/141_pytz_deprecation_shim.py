# pytz_deprecation_shim: пример поддерживаемого API Py2Rust.
# Поддерживается смещение UTC, не произвольные часовые пояса.
from pytz_deprecation_shim import timezone
# UTC — часовой пояс без смещения.
print(timezone('UTC').utcoffset(None))

# Ожидаемый вывод:
# 0:00:00
