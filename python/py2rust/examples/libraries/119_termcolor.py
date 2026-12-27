# termcolor — принудительно красный текст
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# \x1b[31mПривет\x1b[0m

# Поддержан цвет red с force_color=True, не все стили termcolor.

from termcolor import colored
# force_color=True обеспечивает цвет даже без подключённого терминала.
print(colored('Привет', 'red', force_color=True))
