# Формируем байты запроса HTTP/1.1 в памяти; сетевое соединение не открывается.
from h11 import Connection, CLIENT, Request

# Даже если Host расположен в середине списка, h11 выводит его первым.
# Регистр имён заголовков, порядок остальных полей и повторы сохраняются.
wire = Connection(CLIENT).send(Request(
    method="GET",
    target=b"/demo?x=1",
    headers=[("X-Demo-Tag", "one"), (b"HoSt", b"example.invalid:443"),
             ("Accept", "text/plain"), ("X-Demo-Tag", "two")],
))
# Показываем байтовое представление: \r\n — конец строки протокола.
print(wire)
print(len(wire))
