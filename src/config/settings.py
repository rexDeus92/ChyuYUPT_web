import os
from dotenv import load_dotenv

# Загружаем переменные из файла .env в окружение
load_dotenv()

# Получаем токен бота из переменных окружения
BOT_TOKEN = os.getenv("BOT_TOKEN")

# Проверяем, что токен был найден, иначе завершаем работу
if not BOT_TOKEN:
    raise ValueError("Необходимо установить переменную окружения BOT_TOKEN в файле .env")

# Константы для URL-адресов, используемых в парсере
RUSPROFILE_API_URL = "https://www.rusprofile.ru/ajax.php"
RUSPROFILE_BASE_URL = "https://www.rusprofile.ru"
