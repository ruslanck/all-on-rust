# pydantic — модель с именем и числом
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# {'x': 3, 'name': 'hello'} hello 3

# Переводчик здесь не воспроизводит произвольную валидацию и приведение типов Pydantic.

from pydantic import BaseModel
# Определяем модель с обязательными строкой и целым числом.
class Item(BaseModel):
    x: int
    name: str
# Передаём поля по именам; model_dump создаёт снимок данных.
m = Item(name='hello', x=3)
d = m.model_dump()
print(d, d['name'], m.x)
