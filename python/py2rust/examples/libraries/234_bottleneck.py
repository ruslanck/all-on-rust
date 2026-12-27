# bottleneck: среднее без NaN
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '2.0\n'

# NumPy задаёт массив float64.
import numpy as np
# nanmean игнорирует NaN.
from bottleneck import nanmean
# Среднее 1 и 3 равно 2, пропуск не учитывается.
print(nanmean(np.array([1.0, np.nan, 3.0], dtype=np.float64)))
