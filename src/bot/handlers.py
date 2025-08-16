import os
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, FSInputFile
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from src.bot.keyboards import get_main_keyboard, get_company_details_keyboard
from src.services import local_storage_service, rusprofile_parser_service
from src.services.rusprofile_service import get_company_info_by_inn

router = Router()

class SearchState(StatesGroup):
    waiting_for_inn = State()

@router.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "Привет! Я бот для парсинга Rusprofile.\n"
        "Нажмите на кнопку ниже, чтобы начать поиск.",
        reply_markup=get_main_keyboard()
    )

@router.message(F.text == "🔍 Найти компанию по ИНН")
async def cmd_search(message: Message, state: FSMContext):
    await message.answer("Пожалуйста, введите ИНН компании для поиска.")
    await state.set_state(SearchState.waiting_for_inn)

@router.message(SearchState.waiting_for_inn, F.text.isdigit())
async def process_inn(message: Message, state: FSMContext):
    await state.clear()
    inn = message.text

    if local_storage_service.company_exists(inn):
        await message.answer("Эта компания уже есть в нашей базе. Загружаю данные...")
        company_data = local_storage_service.get_company_data(inn)
    else:
        await message.answer("Начинаю поиск. Сначала получаю ссылку на профиль...")
        _, profile_url = get_company_info_by_inn(inn)
        if not profile_url:
            await message.answer("Не удалось найти компанию или получить ссылку по этому ИНН.")
            return

        await message.answer("Ссылка получена. Начинаю сбор данных со страницы...")
        company_data = rusprofile_parser_service.get_full_company_data(profile_url)
        if not company_data:
            await message.answer("Не удалось собрать данные. Возможно, сайт временно недоступен или cookie устарели.")
            return
            
        local_storage_service.save_company_data(inn, company_data)
        await message.answer("Данные успешно собраны и сохранены.")

    if not company_data:
        await message.answer("Произошла ошибка при обработке данных компании.")
        return

    requisites = company_data.get('requisites', {})
    contacts = company_data.get('contacts', {})
    
    card_text = (
        f"<b>{company_data.get('name', 'Без названия')}</b>\n\n"
        f"<b>ИНН:</b> {requisites.get('inn', 'не найден')}\n"
        f"<b>ОГРН:</b> {requisites.get('ogrn', 'не найден')}\n\n"
        f"<b>Контакты:</b>\n"
        f"📞 Телефон: {contacts.get('phone', 'не найден')}\n"
        f"📧 Почта: {contacts.get('email', 'не найден')}\n"
        f"🌐 Сайт: {contacts.get('website', 'не найден')}"
    )
    
    await message.answer(card_text, reply_markup=get_company_details_keyboard(inn))

# --- Обработчики desc, reliab, finance остаются БЕЗ ИЗМЕНЕНИЙ ---

@router.callback_query(F.data.startswith("desc:"))
async def show_description(callback: CallbackQuery):
    inn = callback.data.split(":")[1]
    data = local_storage_service.get_company_data(inn)
    if not data: return await callback.answer("Данные не найдены, попробуйте новый поиск.")
    description = data.get('description', 'Описание не найдено.')
    if len(description) > 4000:
        description = description[:4000] + "\n\n... (описание слишком длинное)"
    await callback.message.answer(f"<b>Описание компании:</b>\n\n{description}")
    await callback.answer()

@router.callback_query(F.data.startswith("reliab:"))
async def show_reliability(callback: CallbackQuery):
    inn = callback.data.split(":")[1]
    data = local_storage_service.get_company_data(inn)
    if not data: return await callback.answer("Данные не найдены, попробуйте новый поиск.")
    reliab_data = data.get('reliability', {})
    facts = reliab_data.get('facts', {})
    text = (f"<b>Оценка надёжности: {reliab_data.get('level', 'Н/Д')}</b>\n\n" f"🟢 Положительных фактов: {facts.get('positive', '0')}\n" f"🟡 Требующих внимания: {facts.get('warning', '0')}\n" f"🔴 Отрицательных: {facts.get('negative', '0')}")
    await callback.message.answer(text)
    await callback.answer()

@router.callback_query(F.data.startswith("finance:"))
async def show_finance(callback: CallbackQuery):
    inn = callback.data.split(":")[1]
    data = local_storage_service.get_company_data(inn)
    if not data: return await callback.answer("Данные не найдены, попробуйте новый поиск.")
    fin_data = data.get('financials', {})
    text = "<b>Финансовые показатели (в тыс. руб.):</b>\n"
    revenue = fin_data.get('revenue', {})
    profit = fin_data.get('net_profit', {})
    years = sorted(set(revenue.keys()) | set(profit.keys()), reverse=True)
    if not years: text += "\nДанные о финансах не найдены."
    for year in years:
        rev_val, prof_val = revenue.get(year, '—'), profit.get(year, '—')
        rev_str = f"{int(rev_val):,}".replace(',', ' ') if rev_val.isdigit() else rev_val
        prof_str = f"{int(prof_val):,}".replace(',', ' ') if prof_val.lstrip('-').isdigit() else prof_val
        text += f"\n<b>{year} год:</b>\n  - Выручка: {rev_str}\n  - Чистая прибыль: {prof_str}\n"
    await callback.message.answer(text)
    await callback.answer()


# --- ИЗМЕНЕННЫЙ ОБРАБОТЧИК ДЛЯ ГРАФА ---
@router.callback_query(F.data.startswith("conn:"))
async def show_connections(callback: CallbackQuery):
    inn = callback.data.split(":")[1]
    company_data = local_storage_service.get_company_data(inn)
    ogrn = company_data.get('requisites', {}).get('ogrn')
    if not company_data or not ogrn:
        return await callback.answer("Недостаточно данных для построения графа.", show_alert=True)

    await callback.message.answer("Начинаю построение графа связей. Это может занять до 30 секунд...")
    
    cookies = rusprofile_parser_service._load_cookies()
    if not cookies:
        return await callback.message.answer("Ошибка: не удалось загрузить cookie для выполнения запроса.")

    screenshot_path = None
    try:
        # Вызываем новую асинхронную функцию
        screenshot_path = await rusprofile_parser_service.create_graph_screenshot(ogrn, cookies)
        if screenshot_path:
            photo = FSInputFile(screenshot_path)
            await callback.message.answer_photo(
                photo,
                caption=f"Граф связей для компании с ИНН {inn}."
            )
        else:
            await callback.message.answer("Не удалось построить граф. Возможно, у компании нет связей или произошла ошибка.")
    finally:
        # Удаляем временный скриншот после отправки
        if screenshot_path and os.path.exists(screenshot_path):
            os.remove(screenshot_path)
    
    await callback.answer()

@router.message(SearchState.waiting_for_inn)
async def process_inn_invalid(message: Message):
    await message.answer("ИНН должен состояться только из цифр. Попробуйте еще раз.")
