# cattrs — превращение attrs-записи в словарь
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# {'y': -9, 'x': 3} 3

from attrs import define
from cattrs import unstructure
# Описываем запись с двумя целыми числами.
@define
class Point:
    y: int
    x: int
# unstructure возвращает отображение имён полей в значения.
m = unstructure(Point(-9, 3))
print(m, m['x'])
