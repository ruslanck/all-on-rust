# html5lib: пример поддерживаемого API Py2Rust.
# Поддержаны плоские парные теги и их текст.
from html5lib import parseFragment
# Разбираем HTML-фрагмент, отключая пространство имён HTML.
print(len(parseFragment('<div>One</div><span>Two</span>', namespaceHTMLElements=False)))
# Первый элемент имеет тег div.
print(parseFragment('<div>One</div><span>Two</span>', namespaceHTMLElements=False)[0].tag)

# Ожидаемый вывод:
# 2
# div
