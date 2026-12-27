# tinycss2: пример поддерживаемого API Py2Rust.
# Метаданные простых объявлений CSS.
from tinycss2 import parse_declaration_list
# Разбираем одно CSS-свойство, пропуская пробелы и комментарии.
print(len(parse_declaration_list('Color : red ! IMPORTANT ;', skip_comments=True, skip_whitespace=True)))
# Имя в нижнем регистре и наличие !important.
print(parse_declaration_list('Color : red ! IMPORTANT ;', skip_comments=True, skip_whitespace=True)[0].lower_name)
print(parse_declaration_list('Color : red ! IMPORTANT ;', skip_comments=True, skip_whitespace=True)[0].important)

# Ожидаемый вывод:
# 1
# color
# True
