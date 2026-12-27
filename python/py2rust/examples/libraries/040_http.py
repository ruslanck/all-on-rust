# Py2Rust: пример 040 — http
# Поддерживается только показанное ограниченное подмножество API.

from http import HTTPStatus
# Получаем название кода HTTP без сетевого запроса.
print(HTTPStatus(404).phrase)

# Ожидаемый вывод:
# Not Found
