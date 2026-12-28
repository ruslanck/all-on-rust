# netCDF4: один настоящий набор данных NETCDF4 внутри локального буфера.
# Ограничение Py2Rust: только координатная переменная x типа int32,
# одна фиксированная размерность x (1..256), без сжатия, без файлового ввода-вывода.
from netCDF4 import Dataset

f = Dataset('data.nc', 'w', format='NETCDF4', memory=0)
f.createDimension('x', 5)
v = f.createVariable('x', 'i4', ('x',))
v[:] = [-2147483648, -2147483647, 0, 7, 2147483647]
v.set_auto_mask(False)  # читаем исходные int32, в том числе стандартный fill value
print(v[:].tolist())
blob = f.close()  # закрытие возвращает настоящий файл NETCDF4 в памяти
f = Dataset('data.nc', 'r', memory=blob)
v = f['x']
v.set_auto_mask(False)
print(v[:].tolist())
f.close()
# Ожидается: дважды [-2147483648, -2147483647, 0, 7, 2147483647]
