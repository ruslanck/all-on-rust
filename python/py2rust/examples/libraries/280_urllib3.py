# Разбор адреса на части. HTTP-запрос не выполняется.
from urllib3.util import parse_url

# Имя хоста переводится в нижний регистр, порт — в целое число.
# Участки /../ удаляются, а проценты нормализуются к верхнему регистру.
print(parse_url("HTTPS://EXAMPLE.INVALID:00443/a/../b%7e?x=%2f#End").host)
print(parse_url("HTTPS://EXAMPLE.INVALID:00443/a/../b%7e?x=%2f#End").port)
print(parse_url("HTTPS://EXAMPLE.INVALID:00443/a/../b%7e?x=%2f#End").url)
# В отличие от Requests, пустой ? сохраняется, а отсутствующий путь — None.
print(parse_url("https://example.invalid?").request_uri)
print(parse_url("https://example.invalid").path)
# Индекс 6 в кортеже Url — фрагмент (текст после #).
print(parse_url("https://example.invalid/#part")[6])
