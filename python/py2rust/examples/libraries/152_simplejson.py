# simplejson: пример поддерживаемого API Py2Rust.
# Скалярные JSON-значения и плоские списки целых.
import simplejson
# JSON-массив превращаем в список целых и выводим его длину.
values = simplejson.loads('[1, -2, 3]')
print(len(values), values[-1])
# Сериализуем обратно в JSON.
print(simplejson.dumps(values))

# Ожидаемый вывод:
# 3 3
# [1, -2, 3]
