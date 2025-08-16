import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from src.config.settings import BOT_TOKEN
from src.bot.handlers import router

async def main():
    # Создаем объект с настройками по умолчанию
    default_properties = DefaultBotProperties(parse_mode=ParseMode.HTML)
    
    # Передаем настройки в инициализатор бота через параметр default
    bot = Bot(token=BOT_TOKEN, default=default_properties)
    
    dp = Dispatcher()
    dp.include_router(router)

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот остановлен")
