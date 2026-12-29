# Геопривязка: левый верхний угол (100, 200), размер пикселя 2 x 3.
from rasterio.transform import from_origin

transform = from_origin(100, 200, 2, 3)
# Масштаб по X, масштаб по Y (направлен вниз), координаты начала.
print(transform.a, transform.e, transform.c, transform.f)
# Преобразуем номер столбца и строки в координаты.
x, y = transform @ (4, 5)
print(x, y)
# Ожидается:
# 2.0 -3.0 100.0 200.0
# 108.0 185.0
# Только from_origin, коэффициенты a..f и литеральные пары; без чтения растров и GDAL.
