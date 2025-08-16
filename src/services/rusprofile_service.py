import logging
import requests
from src.config.settings import RUSPROFILE_API_URL, RUSPROFILE_BASE_URL

logger = logging.getLogger(__name__)

def get_company_info_by_inn(inn: str) -> tuple[str | None, str | None]:
    if not inn.isdigit():
        return None, "ИНН должен состоять только из цифр."

    params = {'query': inn, 'action': 'search'}
    
    headers = {
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'X-Requested-With': 'XMLHttpRequest',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36',
    }

    try:
        response = requests.get(
            RUSPROFILE_API_URL, 
            params=params, 
            headers=headers
        )
        response.raise_for_status()
        data = response.json()

        if data.get("ul_count", 0) > 0 and data.get("success"):
            company_data = data["ul"][0]
            company_name = company_data.get("name")
            partial_link = company_data.get("link") or company_data.get("url")

            if not company_name or not partial_link:
                return None, "В ответе API отсутствуют необходимые данные."
            
            full_url = f"{RUSPROFILE_BASE_URL}{partial_link}"
            logger.info(f"Найдена компания: {company_name} по ИНН {inn}")
            return company_name, full_url
        else:
            logger.warning(f"Компания по ИНН {inn} не найдена.")
            return None, "Компания с таким ИНН не найдена."

    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка сетевого запроса: {e}")
        return None, f"Ошибка сети при обращении к Rusprofile: {e}"
    except (KeyError, IndexError, TypeError):
        logger.error("Не удалось разобрать JSON-ответ от Rusprofile.")
        return None, "Не удалось обработать ответ от сервера."
