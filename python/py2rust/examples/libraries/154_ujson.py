# ujson: пример поддерживаемого API Py2Rust.
# Только плоские литеральные объекты.
import ujson
# Компактный JSON из плоского словаря.
print(ujson.dumps({'name':'desk','size':7}))
# Прямое чтение поля из литерального JSON-текста.
print(ujson.loads('{"size":7}')['size'])

# Ожидаемый вывод:
# {"name":"desk","size":7}
# 7
