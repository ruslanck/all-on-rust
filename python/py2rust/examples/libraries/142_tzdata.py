# tzdata: пример поддерживаемого API Py2Rust.
# Поддержан только ресурс zoneinfo/UTC.
import tzdata
from importlib.resources import files
# Получаем встроенные байты описания часового пояса UTC.
print(len(files(tzdata).joinpath('zoneinfo/UTC').read_bytes()))

# Ожидаемый вывод:
# 111
