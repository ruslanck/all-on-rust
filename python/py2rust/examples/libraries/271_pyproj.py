# Ограниченный пример pyproj: долгота/широта в градусах → x/y в метрах.
# Поддерживаются только EPSG:4326 → EPSG:3857 и явный always_xy=True.
from pyproj import Transformer

t = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
# Пара координат сразу распаковывается в два имени.
x, y = t.transform(0, 0)
print(x, y)
# Повторное преобразование тем же объектом; 180° на экваторе.
x, y = t.transform(180, 0)
print(x, y)
# Ожидается:
# 0.0 0.0
# 20037508.342789244 0.0
