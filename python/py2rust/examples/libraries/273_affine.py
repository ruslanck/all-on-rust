# Перенос точки по плоскости: x на 3, y на -2.
# Поддерживается только Affine.translation и литеральная пара координат.
from affine import Affine

shift = Affine.translation(3, -2)
x, y = shift * (1, 5)
print(x, y)

# Оператор @ выполняет тот же перенос без устаревающего *.
x, y = shift @ (-3, 2)
print(x, y)
# Ожидается:
# 4.0 3.0
# 0.0 0.0
