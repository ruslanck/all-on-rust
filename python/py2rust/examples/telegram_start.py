import os
import telebot

bot = telebot.TeleBot(os.environ["BOT_TOKEN"])


@bot.message_handler(commands=["start"])
def welcome(message):
    bot.reply_to(message, "Привет! Я бот на Rust.")


@bot.message_handler(commands=["help", "about"])
def help_message(message):
    bot.send_message(message.chat.id, "Напиши /start, чтобы поздороваться.")


bot.infinity_polling()
