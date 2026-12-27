# emoji — замена эмодзи текстовыми именами
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# Привет :grinning_face::red_heart::thumbs_up_medium_skin_tone:

from emoji import demojize
# Вместо визуального эмодзи получаем короткое английское имя.
print(demojize('Привет 😀❤️👍🏽', language='en'))
