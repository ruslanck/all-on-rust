# Patsy: из числового столбца строим дизайн-матрицу для линейной модели.
# Ограничение Py2Rust: только точная формула '1 + x' и литеральный список x.
from patsy import dmatrix

matrix = dmatrix('1 + x', {'x': [-2.5, 0.0, 3]})
# Три наблюдения, два столбца: константа (intercept) и x.
print(len(matrix), matrix.shape[0], matrix.shape[1])
# В первом столбце всегда единица; во втором — значение x.
print(float(matrix[0, 0]), float(matrix[0, 1]))
print(float(matrix[-1, -2]), float(matrix[-1, -1]))
# Ожидается:
# 3 3 2
# 1.0 -2.5
# 1.0 3.0
