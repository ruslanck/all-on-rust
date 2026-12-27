# barcode: контрольная цифра EAN-13
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '4006381333931\n'

from barcode import get_barcode_class
# Получаем класс EAN-13 и передаём 12 цифр; get_fullcode дополняет их контрольной.
print(get_barcode_class('ean13')('400638133393').get_fullcode())
