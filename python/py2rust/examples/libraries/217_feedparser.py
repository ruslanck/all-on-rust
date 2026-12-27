# feedparser: чтение заголовков RSS без сети
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'News & notes\n1\nOne\n'

# parse принимает XML RSS из bytes.
from feedparser import parse
# Читаем заголовок канала из локального литерала.
print(parse(b'<rss version="2.0"><channel><title>News &amp; notes</title></channel></rss>').feed.title)
# Считаем записи в маленьком канале.
print(len(parse(b'<rss version="2.0"><channel><title>News</title><item><title>One</title></item></channel></rss>').entries))
# Получаем заголовок первой записи.
print(parse(b'<rss version="2.0"><channel><title>News</title><item><title>One</title></item></channel></rss>').entries[0].title)
