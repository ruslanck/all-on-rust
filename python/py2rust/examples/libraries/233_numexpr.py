# numexpr: сложение массивов NumExpr
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '3.0\n'

# NumPy создаёт входные float64 массивы.
import numpy as np
# NumExpr вычисляет простой выраженный текстом арифметический оператор.
import numexpr as ne
# Передаём два массива через явный local_dict и извлекаем первый результат сложения.
print(float(ne.evaluate("a + b", local_dict={"a":np.array([1.0], dtype=np.float64), "b":np.array([2.0], dtype=np.float64)})[0]))
