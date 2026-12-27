# inflect — множественное число английских существительных
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# children boxes people

from inflect import engine
# Вызываем plural для слов из поддержанного словаря.
print(engine().plural('child'), engine().plural('box'), engine().plural('person'))
