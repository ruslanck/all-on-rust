# holidays: пример поддерживаемого API Py2Rust.
# Поддерживаются только США и 2024 год.
from holidays import country_holidays
# Проверяем, является ли дата федеральным праздником США в 2024 году.
print('2024-01-01' in country_holidays('US', years=[2024]))
# Считаем число праздничных дат.
print(len(country_holidays('US', years=[2024])))

# Ожидаемый вывод:
# True
# 11
