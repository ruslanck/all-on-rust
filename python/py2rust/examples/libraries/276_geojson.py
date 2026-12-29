# Создаём GeoJSON Feature с одной точкой и именем.
from geojson import Feature, Point, dumps, loads

text = dumps(Feature(geometry=Point((12, 45)), properties={"name": "Park"}))
print(text)
# Загружаем сериализованный объект и извлекаем координату и имя.
print(loads(text)["geometry"]["coordinates"][0])
print(loads(text)["properties"]["name"])
