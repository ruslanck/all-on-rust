# Создаём модель запроса GET без отправки данных и без сетевого соединения.
from httpcore import Request, URL

# Httpcore хранит метод, схему, имя хоста и цель запроса как bytes.
print(Request("GET", "HTTPS://EXAMPLE.INVALID:00443/a;b/c;d?x=%2f#End").method)
print(URL(b"HTTPS://EXAMPLE.INVALID:00443/a;b/c;d?x=%2f#End").host)
# Последние параметры пути ;d и фрагмент #End не попадают в target.
# Регистр %2f (в отличие от urllib3) не меняется.
print(Request(b"GET", URL("https://example.invalid/a;b/c;d?x=%2f#End")).url.target)
print(URL("https://example.invalid?").port)
# Порт 0 остаётся в URL, но origin использует стандартный порт HTTPS.
print(URL("https://example.invalid:0/").port)
print(URL("https://example.invalid:0/").origin.port)
print(bytes(URL("HTTPS://EXAMPLE.INVALID:00443/a;b/c;d?x=%2f#End")))
# Ограничение: только локальный разбор литеральных HTTPS URL, без сокетов и других API.
