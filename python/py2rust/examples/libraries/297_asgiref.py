# Local: несколько полей в одном синхронном контексте.
from asgiref.local import Local

context = Local()
context.user = 'Пример'
context.count = 1
alias = context
alias.count = 2
other = Local(thread_critical=True)
other.count = 100

# Алиас разделяет состояние; другой объект имеет собственные поля.
print(context.user, context.count, alias.count, other.count)
# Результат: Пример 2 2 100
