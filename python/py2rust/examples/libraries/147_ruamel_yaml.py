# ruamel.yaml: пример поддерживаемого API Py2Rust.
# Только ограниченные скаляры YAML 1.2.
from ruamel.yaml import YAML
# Безопасный разбор скаляров YAML 1.2: true — bool, yes — текст.
print(YAML(typ='safe').load('True'))
print(YAML(typ='safe').load('yes'))

# Ожидаемый вывод:
# True
# yes
