# polars: сумма и список Polars
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '3\n[1, None, 2] 3\nTrue\n'

# Polars предоставляет Series.
import polars as pl
# Фиксированный Int64 ряд с пропуском.
a = pl.Series([1, None, 2], dtype=pl.Int64)
# Суммируем только присутствующие значения.
print(a.sum())
# to_list возвращает обычный список.
items = a.to_list()
# Выводим список и длину.
print(items, len(items))
# None на позиции 1 означает пропуск.
print(items[1] is None)
