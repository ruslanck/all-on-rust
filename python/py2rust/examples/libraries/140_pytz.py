# pytz — назначение часового пояса UTC
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# 2024-02-29T01:02:03.000004+00:00

# Ограничено UTC, не произвольными часовыми поясами pytz.

from datetime import datetime
from pytz import timezone
# Исходный datetime не имеет часовой зоны; localize назначает UTC.
print(timezone('UTC').localize(datetime(2024, 2, 29, 1, 2, 3, 4)).isoformat())
