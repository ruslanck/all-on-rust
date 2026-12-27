# text_unidecode — транслитерация с text_unidecode
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# Privet, mir! Shchuka

from text_unidecode import unidecode
# У этой библиотеки отдельный адаптер; возвращаются ASCII-строки.
print(unidecode('Привет, мир!'), unidecode('Щука'))
