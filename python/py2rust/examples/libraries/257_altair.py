# Пример: нативная ограниченная спецификация точечного графика Altair.
# Данные должны быть литеральными и иметь явное имя.
import altair as alt

spec = alt.Chart({'name': 'source', 'values': [{'x': 1, 'y': 2}]}).mark_point().to_dict()
print(spec['mark']['type'], spec['$schema'])
print(len(spec['data']['values']), spec['data']['values'][0]['y'])
# Ожидаемый вывод:
# point https://vega.github.io/schema/vega-lite/v6.4.1.json
# 1 2
