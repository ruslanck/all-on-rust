# parsedatetime: пример поддерживаемого API Py2Rust.
# Ограниченная поддержка абсолютных дат.
from parsedatetime import Calendar
from datetime import datetime
# Задаём фиксированное исходное время, чтобы результат не зависел от часов системы.
# Индекс [1] — статус распознавания даты; [0][0] — год результата.
print(Calendar().parse('2024-01-02', sourceTime=datetime(2020,2,29,12,34,56))[1])
print(Calendar().parse('2024-01-02', sourceTime=datetime(2020,2,29,12,34,56))[0][0])

# Ожидаемый вывод:
# 1
# 2024
