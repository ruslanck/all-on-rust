# striprtf: RTF в обычный текст
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'Hello world\nNext\titem {literal}\n'

# rtf_to_text убирает форматирование RTF.
from striprtf.striprtf import rtf_to_text
# \b — жирный текст, \par — новая строка, \tab — табуляция.
text = rtf_to_text(r"{\rtf1\ansi Hello {\b world}\par Next\tab item \{literal\}}")
# Выводим оставшийся текст.
print(text)
