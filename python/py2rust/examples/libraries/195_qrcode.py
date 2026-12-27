# qrcode: QR-код версии 1
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '21 True\n'

from qrcode import QRCode, ERROR_CORRECT_L
from qrcode.util import QRData, MODE_8BIT_BYTE
# Фиксируем версию 1, уровень коррекции L и маску 0, без полей.
q = QRCode(version=1, error_correction=ERROR_CORRECT_L, box_size=1, border=0, mask_pattern=0)
# Используем небольшой ASCII-текст в байтовом режиме.
q.add_data(QRData(b'HELLO', mode=MODE_8BIT_BYTE), optimize=0)
# Строим QR-матрицу фиксированного размера.
q.make(fit=False)
# Матрица содержит 21 строку; её первый модуль закрашен.
print(len(q.get_matrix()), q.get_matrix()[0][0])
