# jinja2: пример поддерживаемого API Py2Rust.
# Только фиксированный placeholder {{ name }}, без произвольного выполнения шаблонов.
from jinja2 import Environment
# В фиксированном шаблоне подставляем name, автоматически экранируя HTML.
print(Environment(autoescape=True).from_string('Hello {{ name }}!').render(name='<desk>'))

# Ожидаемый вывод:
# Hello &lt;desk&gt;!
