# Локальный GET /hello: реальный вызов ASGI без сервера или сети.
# Только плоский словарь из литералов; без параметров, зависимости и динамических маршрутов.
# FastAPI исключает ключи с префиксом _sa по умолчанию.
import asyncio
from fastapi import FastAPI
app = FastAPI()
@app.get('/hello')
async def hello():
    return {'hello': 'мир', 'x': True, 'y': None, 'z': -5}
async def receive():
    raise RuntimeError("receive must not run")
async def send(message):
    await asyncio.sleep(0)
    print(message)
    await asyncio.sleep(0)
asyncio.run(app({'type':'http','method':'GET','path':'/hello','headers':[],'query_string':b''}, receive, send))
# Ожидаемые события ASGI:
# {'type': 'http.response.start', 'status': 200, 'headers': [(b'content-length', b'43'), (b'content-type', b'application/json')]}
# {'type': 'http.response.body', 'body': b'{"hello":"\xd0\xbc\xd0\xb8\xd1\x80","x":true,"y":null,"z":-5}'}
