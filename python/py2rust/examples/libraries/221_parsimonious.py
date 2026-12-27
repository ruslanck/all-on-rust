# parsimonious: разбор с упорядоченным выбором PEG
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'ab\n1\n0\n'

# Grammar создаёт ограниченную грамматику.
from parsimonious.grammar import Grammar
# Сначала пробуем «ab», затем «a»; возвращаем текст узла.
print(Grammar('start = "ab" / "a"').parse("ab").text)
# end — индекс конца совпадения в символах (эмодзи — один символ).
print(Grammar('start = "Привет" / "😀"').parse("😀").end)
# start — индекс начала совпадения.
print(Grammar('start = "ab" / "a"').parse("a").start)
