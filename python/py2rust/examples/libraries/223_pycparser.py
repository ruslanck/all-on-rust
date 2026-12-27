# pycparser: разбор имени переменной C
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'x\n'

# CParser строит синтаксическое дерево C.
from pycparser import c_parser
# Разбираем единственное объявление int и читаем имя первого узла.
print(c_parser.CParser().parse("int x;").ext[0].name)
