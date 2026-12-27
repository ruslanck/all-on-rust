# xmltodict: пример поддерживаемого API Py2Rust.
# Ограничен одиночным XML-элементом.
import xmltodict
# Разбираем один XML-элемент: @id обозначает атрибут, #text — содержимое.
print(xmltodict.parse('<item id="7">desk</item>')['item']['@id'])
print(xmltodict.parse('<item id="7">desk</item>')['item']['#text'])

# Ожидаемый вывод:
# 7
# desk
