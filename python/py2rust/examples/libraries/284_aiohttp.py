# Создаём локальную модель HTTP-ответа с текстом.
# Поддерживаются только литеральные text/status и немедленное чтение .text/.status.
# Сеть, сервер и отправка ответа здесь не используются.
from aiohttp import web

print(web.Response(text="Привет, Rust!").text)
print(web.Response(text="Привет, Rust!").status)
print(web.Response(text="Не найдено", status=404).status)
