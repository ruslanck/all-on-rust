# defusedxml: пример поддерживаемого API Py2Rust.
# Только простые атрибуты, тег и текст; не общая гарантия XML-безопасности.
from defusedxml.ElementTree import fromstring
# Разбираем фиксированный XML без DTD, ссылок или внешних ресурсов.
print(fromstring('<item id="7">desk</item>', forbid_dtd=True).tag)
print(fromstring('<item id="7">desk</item>', forbid_dtd=True).get('id'))

# Ожидаемый вывод:
# item
# 7
