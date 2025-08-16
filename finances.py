import httpx
import json
import logging
from bs4 import BeautifulSoup, Tag
from typing import Dict, Any

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def _load_cookies() -> Dict[str, str]:
    try:
        with open('cookies.json', 'r') as f:
            cookies_data = json.load(f)
        return {cookie['name']: cookie['value'] for cookie in cookies_data['cookies']}
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        logging.error("Файл cookies.json не найден или имеет неверный формат.")
        return {}

# ИСПРАВЛЕННАЯ ВЕРСИЯ ФУНКЦИИ
def _parse_financials(soup: BeautifulSoup) -> Dict[str, Any]:
    data = {}
    # Ищем обе таблицы, а не одну
    tables = soup.find_all('table', class_='accounting-table')
    if len(tables) < 2:
        logging.warning("На странице финансов не найдены обе таблицы (заголовки и данные).")
        return data

    header_table, data_table = tables[0], tables[1]

    # Извлекаем годы из таблицы с заголовками
    headers = [th.text.strip() for th in header_table.find_all('th')]
    years = [h for h in headers if h.isdigit()]
    
    # Извлекаем данные из второй таблицы
    rows = data_table.find_all('tr')
    for row in rows:
        cols = row.find_all('td')
        if len(cols) < 2:
            continue
        
        metric_name = cols[0].get_text(strip=True)
        # Собираем значения только для найденных годов
        values = [v.get_text(strip=True).replace(' ', '') for v in cols[1:len(years)+1]]
        
        metric_key = None
        if "Выручка" in metric_name:
            metric_key = "revenue"
        elif "Чистая прибыль" in metric_name:
            metric_key = "net_profit"
        
        if metric_key:
            data[metric_key] = {year: val for year, val in zip(years, values) if val and val != '-'}
            
    return data

def test_finance_parser(ogrn: str):
    url = f"https://www.rusprofile.ru/accounting?ogrn={ogrn}"
    cookies = _load_cookies()
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36'}

    try:
        with httpx.Client(cookies=cookies, headers=headers) as client:
            response = client.get(url)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, 'lxml')
            
            financial_data = _parse_financials(soup)
            
            print("-" * 50)
            print("Результат парсинга финансовых данных:")
            if financial_data:
                print(json.dumps(financial_data, indent=4, ensure_ascii=False))
            else:
                print("Данные не найдены.")
            print("-" * 50)

    except httpx.HTTPStatusError as e:
        print(f"Ошибка! Сервер вернул статус {e.response.status_code}")
    except Exception as e:
        print(f"Произошла ошибка: {e}")

if __name__ == "__main__":
    # Используйте ОГРН компании, где точно есть финансовые данные
    test_ogrn = "1221600063849" 
    test_finance_parser(test_ogrn)
