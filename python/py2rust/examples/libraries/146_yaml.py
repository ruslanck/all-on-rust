# yaml: пример поддерживаемого API Py2Rust.
# Поддерживаются безопасные скалярные целые и bool.
import yaml
# Читаем целое число и логическое значение YAML 1.1.
print(yaml.safe_load('-7'))
print(yaml.safe_load('YES'))
# Записываем логическое значение в текст YAML.
print(yaml.safe_dump(False))

# Ожидаемый вывод:
# -7
# True
# false
# ...
