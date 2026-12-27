# Py2Rust: пример 035 — tomllib
# Поддерживается только показанное ограниченное подмножество API.

import tomllib
# Разбираем TOML из строки; ключи таблицы задаём явно.
config = tomllib.loads("[app]\nname = 'Demo'")
print(config['app']['name'])

# Ожидаемый вывод:
# Demo
