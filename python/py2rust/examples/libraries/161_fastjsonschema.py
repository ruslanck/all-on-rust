# fastjsonschema: пример поддерживаемого API Py2Rust.
# Только ограниченные литеральные схемы и поля.
import fastjsonschema
# Компилируем фиксированную схему, проверяем число и возвращаем его.
print(fastjsonschema.compile({'type':'integer'})(42))
# Проверяем обязательный ключ и сразу получаем его значение.
print(fastjsonschema.compile({'type':'object','required':['a']})({'a':'desk'})['a'])

# Ожидаемый вывод:
# 42
# desk
