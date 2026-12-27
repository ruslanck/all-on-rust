# svgwrite: создание XML-фрагмента прямоугольника
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '<rect fill="#aBc123" height="40" width="30" x="-1" y="2" />\n'

# Drawing создаёт SVG-холст.
from svgwrite import Drawing
# rect принимает положение, размер и цвет; tostring возвращает XML.
print(Drawing().rect(insert=(-1,2),size=(30,40),fill='#aBc123').tostring())
