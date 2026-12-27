# inflection — преобразование формата имён
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# my_http2_server
# ApiV2Client

from inflection import underscore, camelize
# underscore превращает CamelCase в snake_case.
print(underscore('myHTTP2Server'))
# camelize выполняет обратное преобразование с заглавной буквой.
print(camelize('api_v2_client'))
