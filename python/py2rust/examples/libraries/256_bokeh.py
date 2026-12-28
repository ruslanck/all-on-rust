# Пример: получить имена и значения столбцов источника данных Bokeh.
# Нативно поддерживаются только равные по длине списки целых чисел
# с уникальными текстовыми ключами; графики и браузер не используются.
from bokeh.models import ColumnDataSource

print(ColumnDataSource({'z': [1, 2], 'a': [3, 4]}).column_names)  # ['z', 'a']
print(ColumnDataSource({'z': [1, 2], 'a': [3, 4]}).data['a'])  # [3, 4]
