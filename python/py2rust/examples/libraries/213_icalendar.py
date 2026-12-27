# icalendar: название календарного события
# Пример только проверенного подмножества Py2Rust; не полный API библиотеки.
# Ожидаемый stdout: 'Привет, мир\n'

# Calendar читает формат iCalendar.
from icalendar import Calendar
# Встроенный календарь содержит одно событие (VEVENT).
# walk выбирает событие; читаем свойство SUMMARY как обычную строку.
print(str(Calendar.from_ical(
    "BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//Test//EN\nBEGIN:VEVENT\n"
    "SUMMARY:Привет\\, мир\nEND:VEVENT\nEND:VCALENDAR\n"
).walk("VEVENT")[0]["SUMMARY"]))
