# xlsxwriter: создание Excel с буквальной строкой
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый результат: Одна строка Base64: XLSX с листом Sheet1, A1 содержит буквальную строку =literal & Привет, не формулу. Байты ZIP могут отличаться.

# BytesIO хранит файл в памяти.
import io
# Base64 переносит двоичный файл через stdout.
import base64
# Подключаем xlsxwriter.
import xlsxwriter
# Открываем пустой буфер.
b = io.BytesIO()
# Создаём книгу в режиме in_memory.
w = xlsxwriter.Workbook(b, {"in_memory": True})
# Добавляем лист Sheet1.
s = w.add_worksheet()
# write_string записывает текст, не формулу, в строку 0 и столбец 0 (A1).
s.write_string(0, 0, "=literal & Привет")
# Завершаем файл.
w.close()
# Выводим XLSX в кодировке Base64.
print(base64.b64encode(b.getvalue()).decode("ascii"))
