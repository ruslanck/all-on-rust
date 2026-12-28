# h5netcdf: настоящий NetCDF4 с одной фиксированной координатной переменной x.
# Ограничение Py2Rust: только BytesIO, один размер 1..256, int32 без сжатия,
# профиль HDF5 v0, track_order=False, track_times=False, размер равен списку.
from io import BytesIO
from h5netcdf import File

buffer = BytesIO()
f = File(buffer, 'w', libver='earliest', track_order=False)
f.dimensions['x'] = 3  # создаём фиксированную размерность
variable = f.create_variable('x', ('x',), data=[-2147483648, 0, 2147483647], dtype='<i4', track_times=False)
print(variable[:].tolist())
f.close()  # теперь двоичный NetCDF4 полностью сформирован
print(len(buffer.getvalue()))  # 1668 байт
f = File(buffer, 'r', libver='earliest', track_order=False)
print(f['x'][:].tolist())  # читаем из настоящих сохранённых байтов
f.close()
# Ожидается:
# [-2147483648, 0, 2147483647]
# 1668
# [-2147483648, 0, 2147483647]
