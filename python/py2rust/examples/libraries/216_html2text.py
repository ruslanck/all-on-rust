# html2text: простой HTML-абзац в текст
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'Привет world\n\nLocal fragment\n'

# html2text убирает разметку и возвращает Markdown-подобный текст.
from html2text import html2text
# Разбираем локальный абзац: лишний пробел сжимается.
print(html2text('<p>Привет  world</p>'), end='')
# Локальная ссылка: выводится только её подпись, а bodywidth=0 отключает перенос по ширине.
print(html2text('<p><a href="#section">Local fragment</a></p>', bodywidth=0), end='')
