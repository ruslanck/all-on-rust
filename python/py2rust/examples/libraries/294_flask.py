# Локальный тест Flask, без запуска HTTP-сервера или обращения к сети.
from flask import Flask

app = Flask(__name__)

@app.get('/hello')
def hello():
    return 'Привет, Rust!'

# test_client вызывает зарегистрированный GET-обработчик внутри процесса.
client = app.test_client()
response = client.get('/hello')
print(response.status_code)
print(response.headers['Content-Type'])
print(response.headers['Content-Length'])
print(response.get_data(as_text=True))
# Результат:
# 200
# text/html; charset=utf-8
# 19
# Привет, Rust!
