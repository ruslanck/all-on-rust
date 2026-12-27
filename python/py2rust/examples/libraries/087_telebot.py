# telebot — бот с двумя обработчиками команд
# Пример проверяемого подмножества API, не полной библиотеки.

# Только отдельный telebot-конвертер; без токена и интернета проверяйте с --dry-run. См. TELEGRAM.md.

# НЕ запускайте Python-файл напрямую: это шаблон настоящего бота.
# Проверка выполняется отдельным telebot_to_rust.py, см. TELEGRAM.md.
import os
import telebot

# Токен берётся из окружения только при реальном запуске; не храните его в коде.
bot = telebot.TeleBot(os.environ["BOT_TOKEN"])

# /start: ответ на конкретное входящее сообщение.
@bot.message_handler(commands=["start"])
def welcome(message):
    bot.reply_to(message, "Привет! Я бот на Rust.")

# /help и /about: отдельное сообщение в том же чате.
@bot.message_handler(commands=["help", "about"])
def help_message(message):
    bot.send_message(message.chat.id, "Напиши /start, чтобы поздороваться.")

# При реальном запуске слушает входящие обновления; при dry-run сети нет.
bot.infinity_polling()
