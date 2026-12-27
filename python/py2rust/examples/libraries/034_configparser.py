# Py2Rust: пример 034 — configparser
# Поддерживается только показанное ограниченное подмножество API.

import configparser
# Отключаем интерполяцию и читаем короткий INI-текст.
config = configparser.ConfigParser(interpolation=None)
config.read_string('[app]\nname = Demo')
print(config.get('app', 'name'))

# Ожидаемый вывод:
# Demo
