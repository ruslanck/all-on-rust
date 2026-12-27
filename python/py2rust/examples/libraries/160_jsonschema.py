# jsonschema: пример поддерживаемого API Py2Rust.
# Локальные схемы только type/required, без внешних ссылок.
from jsonschema import Draft202012Validator
# Схема требует объект с ключом name.
print(Draft202012Validator({'type':'object','required':['name']}).is_valid({'name':'desk'}))
# Пустой объект не удовлетворяет обязательному полю.
print(Draft202012Validator({'type':'object','required':['name']}).is_valid({}))

# Ожидаемый вывод:
# True
# False
