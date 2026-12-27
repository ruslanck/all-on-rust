# svgpathtools: длина отрезка SVG
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '5.0\n'

# parse_path разбирает описание пути SVG.
from svgpathtools import parse_path
# M — начальная точка (0,0), L — конечная (3,4); length вычисляет длину.
print(parse_path('M 0 0 L 3 4').length())  # 5.0
