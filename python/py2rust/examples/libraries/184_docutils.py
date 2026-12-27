# docutils: пример поддерживаемого API Py2Rust.
# Только ограниченные заголовки с шестью точными настройками.
from docutils.core import publish_parts
# Из простого reStructuredText-заголовка извлекаем title. Настройки отключают внешние включения и raw.
print(publish_parts('Desk\n====', writer_name='html5', settings_overrides={'file_insertion_enabled':False,'raw_enabled':False,'stylesheet_path':'','embed_stylesheet':False,'halt_level':2,'_disable_config':True})['title'])

# Ожидаемый вывод:
# Desk
