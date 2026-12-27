# dateutil — прибавление календарного месяца
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# 2000-02-29

from datetime import date
from dateutil.relativedelta import relativedelta
# В 2000 году февраль високосный: 31 января + месяц = 29 февраля.
print((date.fromisoformat('2000-01-31') + relativedelta(months=1)).isoformat())
