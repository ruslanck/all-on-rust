# pyarrow: массив Arrow с пропуском
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '[1, None, 2] 3\nTrue\n'

# PyArrow предоставляет массивы с явным типом.
import pyarrow as pa
# Создаём int64 массив с отсутствующим значением.
a = pa.array([1, None, 2], type=pa.int64())
# to_pylist даёт список Python.
items = a.to_pylist()
# Выводим элементы и длину исходного массива.
print(items, len(a))
# Проверяем, что второй элемент — None.
print(items[1] is None)
