# sqlglot: приведение SELECT к канонической записи
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'SELECT a FROM t\n'

# sqlglot разбирает SQL.
import sqlglot
# parse_one распознаёт один простой SELECT; sql возвращает нормализованный текст.
print(sqlglot.parse_one(" select a from t; ").sql())
