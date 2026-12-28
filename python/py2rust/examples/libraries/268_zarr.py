# Zarr: создаём одномерный массив в подлинном хранилище Zarr v3 в памяти.
# Ограничение Py2Rust: только целые int32, явные shape/chunks,
# регулярная разбивка, little-endian bytes codec, без сжатия и диска.
from zarr import zeros, open_array
from zarr.storage import MemoryStore
from zarr.codecs import BytesCodec

store = MemoryStore()
a = zeros(shape=(3,), dtype='int32', chunks=(2,), store=store, zarr_format=3, codecs=[BytesCodec(endian='little')])
print(a[:].tolist())  # [0, 0, 0]
a[:] = [-2147483648, 0, 2147483647]
print(a[:].tolist())  # [-2147483648, 0, 2147483647]
print(a.nbytes_stored())  # 499 байт JSON + 2 чанка по 8 байт = 515
print(a.nchunks_initialized)  # 2 реально записанных чанка
b = open_array(store, mode='r', zarr_format=3)
print(b[:].tolist())  # читаем из хранилища после открытия
# Перезапись нулями: чанки удаляются, данные снова берутся из fill_value.
a[:] = [0, 0, 0]
print(b[:].tolist())  # [0, 0, 0]: новое чтение видит изменение хранилища
print(b.nbytes_stored())  # 499
print(b.nchunks_initialized)  # 0
