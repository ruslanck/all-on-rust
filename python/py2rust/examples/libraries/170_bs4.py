# bs4: пример поддерживаемого API Py2Rust.
# Только извлечение простого title.
from bs4 import BeautifulSoup
# Парсим небольшой HTML-фрагмент и извлекаем текст заголовка страницы.
print(BeautifulSoup('<html><head><title>Hello</title></head></html>', 'html.parser').find('title').get_text())

# Ожидаемый вывод:
# Hello
