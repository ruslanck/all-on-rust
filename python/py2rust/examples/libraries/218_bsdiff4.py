# bsdiff4: получение обновлённых байтов по бинарной разнице
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: "b'ABCextra'\n"

# bsdiff4 строит и применяет бинарную разницу.
import bsdiff4 as b
# diff сравнивает старые и новые bytes; patch восстанавливает новые из старых.
print(b.patch(b'abc', b.diff(b'abc', b'ABCextra')))
