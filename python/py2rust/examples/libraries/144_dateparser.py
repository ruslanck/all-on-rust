# dateparser: пример поддерживаемого API Py2Rust.
# Допустимы валидные даты YYYY-MM-DD, не произвольные фразы.
from dateparser import parse
# Разбираем дату заданного формата и выводим ISO 8601.
print(parse('2024-02-29', languages=['en']).isoformat())

# Ожидаемый вывод:
# 2024-02-29T00:00:00
