# cssselect: пример поддерживаемого API Py2Rust.
# Преобразование строки, не исполнение XPath.
from cssselect import GenericTranslator
# Преобразуем простой CSS-селектор с идентификатором в строку XPath.
print(GenericTranslator().css_to_xpath('#foo'))

# Ожидаемый вывод:
# descendant-or-self::*[@id = 'foo']
