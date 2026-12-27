# pandas: сумма pandas с пропусками
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '3\n3\n'

# pandas предоставляет Series — одномерные данные.
import pandas as pd
# Int64 допускает пропущенные значения (None).
a = pd.Series([1, None, 2], dtype="Int64")
# Число строк включает пропуск.
print(len(a))
# skipna=True пропускает отсутствующее значение и суммирует 1+2.
print(a.sum(skipna=True))
