# Py2Rust: пример 039 — urllib
# Поддерживается только показанное ограниченное подмножество API.

from urllib.parse import quote
# percent-кодирование пробела; сетевой запрос не отправляется.
print(quote('hello world', safe=''))

# Ожидаемый вывод:
# hello%20world
