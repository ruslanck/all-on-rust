# tomlkit: пример поддерживаемого API Py2Rust.
# Поддержан непосредственный неизменённый round-trip.
import tomlkit
# Парсим и сразу записываем TOML обратно: комментарий и форматирование сохраняются.
print(tomlkit.dumps(tomlkit.parse('a= "desk # 1"  # note\n[Room]\nflag=true')))

# Ожидаемый вывод:
# a= "desk # 1"  # note
# [Room]
# flag=true
