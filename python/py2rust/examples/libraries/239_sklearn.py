# sklearn: стандартизация столбцов
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '2 2 2.0\n'

# NumPy задаёт числовые матрицы float64.
import numpy as np
# StandardScaler обучается на среднем и дисперсии каждого столбца.
from sklearn.preprocessing import StandardScaler
# fit принимает обучающую матрицу, transform масштабирует новые данные.
x = StandardScaler().fit(np.array([[1.,2.],[3.,2.]], dtype=np.float64)).transform(np.array([[2.,2.],[4.,3.]], dtype=np.float64))
# Выводим число строк, столбцов и элемент второй строки первого столбца.
print(len(x), x.shape[1], float(x[1,0]))
