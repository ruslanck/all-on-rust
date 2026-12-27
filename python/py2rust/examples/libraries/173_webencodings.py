# webencodings: пример поддерживаемого API Py2Rust.
# Поддержана версионированная таблица псевдонимов.
from webencodings import lookup
# Получаем каноническое имя кодировки по известному псевдониму.
print(lookup('cp1251').name)
print(lookup('ascii').name)

# Ожидаемый вывод:
# windows-1251
# windows-1252
