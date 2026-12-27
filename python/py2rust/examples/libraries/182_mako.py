# mako: пример поддерживаемого API Py2Rust.
# Нет Python-выражений, управляющих конструкций или произвольного выполнения.
from mako.template import Template
# Подставляем обычную строку в единственный поддержанный placeholder.
print(Template('Hello ${name}!').render(name='desk'))

# Ожидаемый вывод:
# Hello desk!
