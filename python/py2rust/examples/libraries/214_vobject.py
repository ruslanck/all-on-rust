# vobject: чтение имени синтетического контакта
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'Synthetic Example\n'

# readOne читает одну vCard.
from vobject import readOne
# Читаем FN — отображаемое имя; карточка вымышлена, личных данных нет.
print(readOne("BEGIN:VCARD\r\nVERSION:3.0\r\nN:;;;;\r\nFN:Synthetic Example\r\nEND:VCARD\r\n").fn.value)
