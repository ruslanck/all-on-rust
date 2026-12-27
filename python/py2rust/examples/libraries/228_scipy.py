# scipy: логистическая функция
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '0.5\n1\n'

# NumPy создаёт входной массив float64.
import numpy as np
# expit вычисляет 1 / (1 + exp(-x)).
from scipy.special import expit
# Читаем результат при x=0: ровно 0.5.
print(float(expit(np.array([-710.0, 0.0, 1.0], dtype=np.float64))[1]))
# Подсчитываем элементы результата для массива из одного числа.
print(len(expit(np.array([1.0], dtype=np.float64))))
