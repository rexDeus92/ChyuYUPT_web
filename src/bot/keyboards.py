from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

def get_main_keyboard() -> ReplyKeyboardMarkup:
    buttons = [
        [KeyboardButton(text="🔍 Найти компанию по ИНН")],
    ]
    keyboard = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    return keyboard

def get_company_details_keyboard(inn: str) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="📄 Описание", callback_data=f"desc:{inn}")],
        [InlineKeyboardButton(text="📊 Финансы", callback_data=f"finance:{inn}")],
        [InlineKeyboardButton(text="🛡️ Надёжность", callback_data=f"reliab:{inn}")],
        [InlineKeyboardButton(text="🕸️ Граф связей", callback_data=f"conn:{inn}")]
    ]
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard
