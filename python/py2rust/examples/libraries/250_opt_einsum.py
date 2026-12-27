# opt_einsum: скалярное произведение двух векторов
# Пример только ограниченного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '32.0\n'

# NumPy создаёт входные векторы float64.
import numpy as np
# contract сворачивает массивы по заданной формуле индексов.
from opt_einsum import contract
# i,i-> умножает элементы попарно и суммирует: 1×4 + 2×5 + 3×6.
a = float(contract("i,i->", np.array([1.,2.,3.], dtype=np.float64), np.array([4.,5.,6.], dtype=np.float64)))
# Выводим скалярное произведение: 32.0.
print(a)
