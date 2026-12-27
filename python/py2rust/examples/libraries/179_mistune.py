# mistune: пример поддерживаемого API Py2Rust.
# Обычные абзацы, без расширенных конструкций.
from mistune import create_markdown
# Обычный текст превращается в HTML-абзац, а символ & экранируется.
print(create_markdown()('x & y'), end='')

# Ожидаемый вывод:
# <p>x &amp; y</p>
