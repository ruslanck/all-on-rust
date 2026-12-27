# orjson: пример поддерживаемого API Py2Rust.
# Поддержан ограниченный набор скаляров и плоских словарей.
import orjson
# Быстрая сериализация плоского словаря возвращает байты.
print(orjson.dumps({'name':'desk','size':7,'flag':True}))
# Декодируем целочисленный JSON-скаляр.
print(orjson.loads(b'-7'))

# Ожидаемый вывод:
# b'{"name":"desk","size":7,"flag":true}'
# -7
