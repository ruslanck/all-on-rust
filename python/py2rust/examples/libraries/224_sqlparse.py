# sqlparse: разделение SQL-команд
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: '[\'SELECT 1;\', "SELECT \'a;b\'"]\n'

# sqlparse анализирует текст SQL.
import sqlparse
# Разделяем две команды SELECT; точка с запятой внутри кавычек остаётся частью строки.
print(sqlparse.split("SELECT 1; SELECT 'a;b'"))
