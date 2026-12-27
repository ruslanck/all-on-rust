# soupsieve: пример поддерживаемого API Py2Rust.
# Литеральные HTML-фрагменты и простой tag.class.
from bs4 import BeautifulSoup
from soupsieve import select
# CSS-селектор div.note выбирает элементы div с классом note.
print(len(select('div.note', BeautifulSoup("<div class='note'>First</div><div class='note'>Second</div>", 'html.parser'))))
# Последний выбранный элемент содержит Second.
print(select('div.note', BeautifulSoup("<div class='note'>First</div><div class='note'>Second</div>", 'html.parser'))[-1].get_text())

# Ожидаемый вывод:
# 2
# Second
