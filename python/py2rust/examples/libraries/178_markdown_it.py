# markdown_it: пример поддерживаемого API Py2Rust.
# Ограниченные заголовки и списки CommonMark.
from markdown_it import MarkdownIt
# Режим CommonMark превращает простой маркированный список в HTML.
print(MarkdownIt('commonmark').render('- One\n- Two'), end='')

# Ожидаемый вывод:
# <ul>
# <li>One</li>
# <li>Two</li>
# </ul>
