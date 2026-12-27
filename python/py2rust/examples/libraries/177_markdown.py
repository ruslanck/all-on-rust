# markdown: пример поддерживаемого API Py2Rust.
# Поддерживаются ATX-заголовки и обычные абзацы.
import markdown
# Преобразуем Markdown-заголовок и обычный абзац в HTML.
print(markdown.markdown('# One\nbody'))

# Ожидаемый вывод:
# <h1>One</h1>
# <p>body</p>
