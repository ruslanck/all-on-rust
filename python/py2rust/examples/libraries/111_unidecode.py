# unidecode — транслитерация русских букв
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# Privet, mir! Shchuka

from unidecode import unidecode
# Переводим проверенные кириллические символы в латиницу.
print(unidecode('Привет, мир!'), unidecode('Щука'))
