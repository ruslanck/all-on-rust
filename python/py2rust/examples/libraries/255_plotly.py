# Две оси точек: читаем координаты из JSON-описания, без открытия графика.
# Нативная поддержка только заданных целочисленных списков x/y и полей x, y, type.
import plotly.graph_objects as go

print(go.Scatter(x=[1, 2], y=[3, 5]).to_plotly_json()['x'])  # [1, 2]
print(go.Scatter(x=[1, 2], y=[3, 5]).to_plotly_json()['type'])  # scatter
