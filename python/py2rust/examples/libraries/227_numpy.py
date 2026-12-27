# numpy: форма и сумма целочисленного массива
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '(3,)\n0\n0\n'

# NumPy работает с массивами.
import numpy as np
# Фиксированный одномерный массив из трёх int64.
a = np.array([1, 2, -3], dtype=np.int64)
# shape показывает форму.
print(a.shape)
# sum суммирует элементы с заданным типом int64.
print(a.sum(dtype=np.int64))
# Функция np.sum даёт тот же результат; int превращает его в целое.
print(int(np.sum(a, dtype=np.int64)))
