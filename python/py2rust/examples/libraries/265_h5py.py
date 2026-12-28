# h5py: создаём настоящий HDF5 в памяти с одним набором int32.
# Ограничение Py2Rust: только фиксированный набор 'data', без сжатия,
# файл v0 (libver='earliest'), литералы int32 и только BytesIO.
from io import BytesIO
from h5py import File

buffer = BytesIO()
f = File(buffer, 'w', libver='earliest')
dataset = f.create_dataset('data', data=[-2147483648, 0, 2147483647], dtype='<i4', track_times=False)
print(dataset[:].tolist())
f.close()  # закрываем HDF5, сам BytesIO остаётся доступен
print(len(buffer.getvalue()))  # размер настоящего двоичного HDF5: 1412 байт
f = File(buffer, 'r', libver='earliest')
print(f['data'][:].tolist())  # читаем из сохранённых байтов HDF5
f.close()
# Ожидается:
# [-2147483648, 0, 2147483647]
# 1412
# [-2147483648, 0, 2147483647]
