# Ограниченный пример: два совпадающих пункта и расстояние по экватору.
# Только непосредственное чтение поля s12 (метры).
from geographiclib.geodesic import Geodesic

same = Geodesic.WGS84.Inverse(0, 0, 0, 0)["s12"]
one_degree = Geodesic.WGS84.Inverse(0, 0, 0, 1)["s12"]
print(same)
print(one_degree)
# Ожидается:
# 0.0
# 111319.49079327357
