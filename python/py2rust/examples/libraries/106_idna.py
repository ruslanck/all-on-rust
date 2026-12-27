# idna — кодирование международного домена
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# b'xn--bcher-kva.de' bücher.de

# Никаких обращений к DNS или сети.

from idna import encode, decode
# Преобразуем Unicode-имя в ASCII-совместимую форму IDNA.
a = encode('bücher.de', uts46=False)
# Обратное преобразование возвращает исходное имя.
print(a, decode(a))
