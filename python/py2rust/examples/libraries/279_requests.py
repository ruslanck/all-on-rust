# Формируем адрес запроса, но не отправляем его в сеть.
from requests import Request

# Порядок пар сохраняется. Повторяющийся ключ допустим в списке пар,
# пробелы заменяются на +, а специальные символы кодируются в %XX.
url = Request("GET", "https://example.invalid/search?source=demo#results",
              params=[("q", "hello world"), ("tag", ["a+b", "Русский"]),
                      ("tag", "last"), ("skip", None)]).prepare().url
print(url)
# Ограничение: только сборка HTTPS URL из литералов, без HTTP-запроса.
