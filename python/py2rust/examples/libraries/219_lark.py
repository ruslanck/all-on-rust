# lark: дерево разбора арифметики
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'start\n  add\n    number\t2\n    mul\n      number\t3\n      number\t4\n\n'

# Lark строит синтаксический анализатор.
from lark import Lark
# Фиксированная грамматика задаёт +, -, *, / и скобки; pretty печатает дерево, а не вычисляет выражение.
print(Lark('start: sum\n?sum: sum "+" product -> add\n    | sum "-" product -> sub\n    | product\n?product: product "*" atom -> mul\n        | product "/" atom -> div\n        | atom\n?atom: NUMBER -> number\n     | "(" sum ")"\nNUMBER: /[0-9]+/\n%ignore /[ \\t]+/\n', parser='lalr').parse('2 + 3 * 4').pretty())
