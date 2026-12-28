# Расстояние между двумя точками в плоской системе координат.
from shapely.geometry import Point

a = Point(0, 0)
b = Point(3, 4)
print(a.distance(b))  # 5.0

# Это ограниченный нативный Point.distance, не полная библиотека Shapely.
print(Point(-0.0, 0).distance(a))  # 0.0
