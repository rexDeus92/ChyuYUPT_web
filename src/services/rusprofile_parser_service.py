import httpx
import json
import logging
import os
import random
import asyncio
from typing import Dict, Any
from bs4 import BeautifulSoup, Tag
from pyvis.network import Network
from playwright.async_api import async_playwright

from src.config.settings import RUSPROFILE_BASE_URL, RUSPROFILE_API_URL

logger = logging.getLogger(__name__)

# --- Все функции до create_graph_screenshot остаются БЕЗ ИЗМЕНЕНИЙ ---

def _load_cookies() -> Dict[str, str]:
    try:
        with open('cookies.json', 'r') as f:
            cookies_data = json.load(f)
        return {cookie['name']: cookie['value'] for cookie in cookies_data['cookies']}
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        logger.error("Файл cookies.json не найден или имеет неверный формат.")
        return {}

def _get_page_soup(client: httpx.Client, url: str) -> BeautifulSoup | None:
    try:
        response = client.get(url)
        response.raise_for_status()
        return BeautifulSoup(response.text, 'lxml')
    except (httpx.RequestError, httpx.HTTPStatusError) as e:
        logger.error(f"Ошибка при запросе страницы {url}: {e}")
        return None

def _parse_reliability(soup: BeautifulSoup) -> Dict[str, Any]:
    data = {"level": "Не найдено", "facts": {}}
    tile = soup.find('div', class_='reliability-tile')
    if not isinstance(tile, Tag): return data
    level_tag = tile.find('h2', class_='tile-item__title')
    if level_tag and 'data-label' in level_tag.attrs:
        data["level"] = level_tag['data-label']
    facts_list = tile.find_all('li')
    for fact in facts_list:
        count_tag = fact.find('a', class_='count')
        if not count_tag: continue
        count_text = count_tag.get_text(strip=True)
        fact_text = fact.get_text(strip=True)
        if "Положительных" in fact_text: data["facts"]["positive"] = count_text
        elif "Требующих внимания" in fact_text: data["facts"]["warning"] = count_text
        elif "Отрицательных" in fact_text: data["facts"]["negative"] = count_text
    return data

def _parse_requisites(soup: BeautifulSoup) -> Dict[str, Any]:
    data = {}
    ogrn_tag = soup.find('span', id='clip_ogrn')
    if ogrn_tag: data['ogrn'] = ogrn_tag.text.strip()
    inn_tag = soup.find('span', id='clip_inn')
    if inn_tag: data['inn'] = inn_tag.text.strip()
    kpp_tag = soup.find('span', id='clip_kpp')
    if kpp_tag: data['kpp'] = kpp_tag.text.strip()
    return data

def _parse_contacts(soup: BeautifulSoup) -> Dict[str, Any]:
    data = {}
    contacts_block = soup.find('div', id='contacts-row')
    if not isinstance(contacts_block, Tag): return data
    phone_tag = contacts_block.find('a', itemprop='telephone')
    if phone_tag: data['phone'] = phone_tag.get('href').replace('tel:', '')
    email_tag = contacts_block.find('a', itemprop='email')
    if email_tag: data['email'] = email_tag.get('href').replace('mailto:', '')
    site_tag = contacts_block.find('a', itemprop='url')
    if site_tag: data['website'] = site_tag.get('href')
    return data

def _parse_description(soup: BeautifulSoup) -> str:
    description_div = soup.find('div', class_='company-description__text')
    return description_div.get_text(separator='\n\n', strip=True) if description_div else "Описание не найдено."

def _parse_financials(soup: BeautifulSoup) -> Dict[str, Any]:
    graph_div = soup.find('div', class_='acc-diagram', attrs={'data-points': True})
    if graph_div and graph_div.get('data-points'):
        try:
            points = json.loads(graph_div['data-points'])
            parsed_data = {'revenue': {}, 'net_profit': {}}
            for point in points:
                metric_name, year_data = point.get('name', ''), point.get('data', {})
                metric_key = 'revenue' if 'Выручка' in metric_name else 'net_profit' if 'Чистая прибыль' in metric_name else None
                if metric_key:
                    for year, value in year_data.items():
                        if value is not None: parsed_data[metric_key][year] = str(value)
            if parsed_data.get('revenue') or parsed_data.get('net_profit'):
                logger.info("Финансовые данные успешно извлечены из JSON-атрибута графика.")
                return parsed_data
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            logger.warning(f"Не удалось извлечь JSON из графика, пробую парсить таблицы. Ошибка: {e}")
    logger.info("Парсинг JSON не удался. Попытка парсинга таблиц.")
    tab_body = soup.find('div', attrs={'data-tab-body': '2_small'})
    if not isinstance(tab_body, Tag): return {}
    tables = tab_body.find_all('table', class_='accounting-table')
    if len(tables) < 2: return {}
    header_table, data_table = tables[0], tables[1]
    headers = [th.text.strip() for th in header_table.find_all('th')]
    years = [h for h in headers if h.isdigit()]
    parsed_data = {'revenue': {}, 'net_profit': {}}
    for row in data_table.find_all('tr'):
        cols = row.find_all('td')
        if len(cols) < 2: continue
        metric_name = cols[0].get_text(strip=True)
        values = [v.get_text(strip=True).replace(' ', '') for v in cols[1:]]
        metric_key = 'revenue' if "Выручка" in metric_name else 'net_profit' if "Чистая прибыль" in metric_name else None
        if metric_key:
            for i, year in enumerate(years):
                if i < len(values) and values[i] and values[i] != '-':
                    parsed_data[metric_key][year] = values[i]
    return parsed_data

async def create_graph_screenshot(ogrn: str, cookies: Dict[str, str]) -> str | None:
    csrf_token = cookies.get('__Host-csrf-token')
    if not csrf_token:
        logger.error("CSRF-токен не найден. Невозможно запросить граф связей.")
        return None

    params = {'action': 'affiliates', 'ogrn': ogrn, 'root': ogrn, 'id': ogrn, 'table': '1', 'cacheKey': random.random()}
    headers = {'accept': 'application/json, text/plain, */*', 'user-agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36', 'x-csrf-token': csrf_token, 'referer': f'https://www.rusprofile.ru/connections/{ogrn}'}

    try:
        with httpx.Client(cookies=cookies, headers=headers) as client:
            response = client.get(RUSPROFILE_API_URL, params=params)
            response.raise_for_status()
            data = response.json()
        
        if not data.get('success') or not data.get('similar', {}).get('nodes'):
            logger.warning(f"Данные о связях для ОГРН {ogrn} не найдены.")
            return None

        nodes_data = data['similar']['nodes']
        net = Network(height="1200px", width="1200px", notebook=False, directed=False, bgcolor="#FFFFFF", font_color="#333333")
        
        # =================================================================
        # ВОТ КЛЮЧЕВОЕ ИСПРАВЛЕНИЕ: spring_stiffness -> spring_constant
        # =================================================================
        net.set_options("""
        var options = {
          "physics": {
            "barnesHut": {
              "gravitationalConstant": -8000,
              "springConstant": 0.04,
              "springLength": 250,
              "damping": 0.09
            },
            "minVelocity": 0.75
          }
        }
        """)



        for node_id, node_info in nodes_data.items():
            title, label = node_info.get('name', 'N/A'), '\n'.join(node_info.get('name', 'N/A').replace(',', ' ').split())
            node_type = node_info.get('type')

            color, size, font_size = '#d3d3d3', 20, 16
            if node_id == ogrn:
                color, size, font_size = '#ff6961', 40, 24
            elif node_type == 'UL':
                color, size, font_size = '#87ceeb', 25, 18
            elif node_type in ['FL', 'IP']:
                color, size, font_size = '#90ee90', 25, 18
            
            net.add_node(node_id, label=label, title=title, color=color, size=size, font={'size': font_size})

        for source_id, source_info in nodes_data.items():
            for target_id, links in source_info.get('links', {}).items():
                if any(n['id'] == target_id for n in net.nodes):
                    link_type = list(links.keys())[0].replace('_BY', '').replace('ADR_OF', 'АДРЕС').replace('FOUNDER', 'УЧРЕДИТЕЛЬ').replace('CEO', 'ДИРЕКТОР').replace('FOUNDED', 'УЧРЕДИТЕЛЬ')
                    net.add_edge(source_id, target_id, title=link_type, label=link_type, font={'size': 16, 'color': '#a31a1a', 'strokeWidth': 0})
        
        os.makedirs('temp', exist_ok=True)
        html_path = f"temp/graph_{ogrn}.html"
        net.save_graph(html_path)

        screenshot_path = f"temp/graph_{ogrn}.png"
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page()
            await page.goto(f'file://{os.path.abspath(html_path)}', timeout=60000)
            await asyncio.sleep(4)
            await page.screenshot(path=screenshot_path, full_page=True)
            await browser.close()

        if os.path.exists(html_path):
            os.remove(html_path)
            
        logger.info(f"Скриншот графа для ОГРН {ogrn} успешно создан: {screenshot_path}")
        return screenshot_path

    except Exception as e:
        logger.error(f"Произошла ошибка при создании скриншота графа: {e}", exc_info=True)
        return None

def get_full_company_data(profile_url: str) -> Dict[str, Any] | None:
    cookies = _load_cookies()
    if not cookies: return None
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36'}
    with httpx.Client(cookies=cookies, headers=headers, follow_redirects=True) as client:
        main_soup = _get_page_soup(client, profile_url)
        if not main_soup: return None
        company_name_tag = main_soup.find('h1', itemprop='name')
        company_name = company_name_tag.text.strip() if company_name_tag else "Название не найдено"
        requisites = _parse_requisites(main_soup)
        financials = {}
        if 'ogrn' in requisites and requisites['ogrn']:
            accounting_url = f"{RUSPROFILE_BASE_URL}/accounting?ogrn={requisites['ogrn']}"
            accounting_soup = _get_page_soup(client, accounting_url)
            if accounting_soup: financials = _parse_financials(accounting_soup)
        full_data = {"name": company_name, "profile_url": profile_url, "requisites": requisites, "contacts": _parse_contacts(main_soup), "reliability": _parse_reliability(main_soup), "description": _parse_description(main_soup), "financials": financials}
        return full_data
