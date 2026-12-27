# pygments: пример поддерживаемого API Py2Rust.
# Только ограниченные простые присваивания.
from pygments import lex
from pygments.lexers import PythonLexer
# Разбиваем простое присваивание на токены, не исполняя его.
print(len(list(lex('x=1', PythonLexer()))))
# Первый токен — имя переменной.
print(list(lex('x=1', PythonLexer()))[0][1])

# Ожидаемый вывод:
# 4
# x
