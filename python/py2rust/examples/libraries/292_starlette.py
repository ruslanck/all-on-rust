# Локально создаём обычный текстовый ASGI-ответ без сервера и сети.
import asyncio
from starlette.responses import PlainTextResponse

async def receive():
    # Для обычного HTTP-ответа Starlette не вызывает receive.
    raise RuntimeError("receive must not run")

async def send(message):
    # Печатаем каждое реально отправленное событие ASGI.
    print(message)

response = PlainTextResponse("ok")
asyncio.run(response({"type": "http"}, receive, send))
# {'type': 'http.response.start', 'status': 200, 'headers': [(b'content-length', b'2'), (b'content-type', b'text/plain; charset=utf-8')]}
# {'type': 'http.response.body', 'body': b'ok'}
