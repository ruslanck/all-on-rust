# Формируем URL запроса, никуда его не отправляя.
from httpx import Request

# HTTPX возвращает объект URL, поэтому явно преобразуем его в строку.
# Старый query заменяется. Список значений становится повторяющимися
# параметрами, True -> true, None -> пустая строка.
url = str(Request("GET", "https://example.invalid/search?source=demo#results",
                  params={"q": "hello world", "tag": ["a+b", "Русский"],
                          "active": True, "skip": None}).url)
print(url)
# Ограничение: только литеральный HTTPS URL и params без сети.
