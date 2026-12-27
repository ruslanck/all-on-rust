# Py2Rust: пример 038 — email
# Поддерживается только показанное ограниченное подмножество API.

from email.utils import format_datetime
from datetime import datetime, timezone
# Форматируем фиксированную дату UTC, без отправки письма.
print(format_datetime(datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc), usegmt=True))

# Ожидаемый вывод:
# Mon, 01 Jan 2024 12:00:00 GMT
