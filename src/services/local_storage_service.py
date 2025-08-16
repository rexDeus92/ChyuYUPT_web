import json
import logging
import os
from typing import Dict, Any

DATA_DIR = "data"
logger = logging.getLogger(__name__)

def company_exists(inn: str) -> bool:
    os.makedirs(DATA_DIR, exist_ok=True)
    file_path = os.path.join(DATA_DIR, f"{inn}.json")
    return os.path.exists(file_path)

def get_company_data(inn: str) -> Dict[str, Any] | None:
    file_path = os.path.join(DATA_DIR, f"{inn}.json")
    if not company_exists(inn):
        return None
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        logger.error(f"Не удалось прочитать или декодировать файл для ИНН {inn}: {e}")
        return None

def save_company_data(inn: str, data: Dict[str, Any]) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    file_path = os.path.join(DATA_DIR, f"{inn}.json")
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        logger.info(f"Данные для компании с ИНН {inn} успешно сохранены.")
    except IOError as e:
        logger.error(f"Не удалось записать в файл для ИНН {inn}: {e}")
