# typer — команда с одним параметром
# Пример проверяемого подмножества API, не полной библиотеки.

# Ожидаемый stdout (управляющие символы при наличии показаны как escape):
# Привет 😀
# 8

# Для Python: python3 122_typer.py "Привет 😀". Для скомпилированного Rust требуется имя исходника как первый аргумент: ./example 122_typer.py "Привет 😀".

import typer as T
# Автодополнение выключено, оставляем одну команду.
app = T.Typer(add_completion=False)

@app.command()
def greet(name: str) -> None:
    # CLI принимает одну строку; выводим имя и его длину.
    print(name)
    print(len(name))

if __name__ == '__main__':
    app()
