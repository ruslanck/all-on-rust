# wcwidth — ширина текста на терминале
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# 2 1
# 4

from wcwidth import wcwidth, wcswidth
# Иероглиф занимает две колонки; a с диакритикой — одну.
print(wcwidth('宽'), wcswidth('a\u0301'))
print(wcswidth('漢字'))
