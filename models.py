import json
import os

FIELDS = ("id", "date", "product", "volume", "destination", "transport", "status")
DICT_PATH = "dicts.json"

_DEFAULTS = {
    "products": ["АИ-92", "АИ-95", "АИ-100", "ДТ", "Мазут М-100", "Бензин-растворитель", "СУГ"],
    "statuses": ["план", "погрузка", "в пути", "доставлено", "отменено"],
    "transports": ["жд", "авто", "труба", "вода"],
}

def _load_dicts():
    if not os.path.exists(DICT_PATH):
        return {k: set(v) for k, v in _DEFAULTS.items()}
    with open(DICT_PATH, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    return {k: set(v) for k, v in raw.items()}

DICTS = _load_dicts()
PRODUCTS = DICTS["products"]
STATUSES = DICTS["statuses"]
TRANSPORT = DICTS["transports"]

DATE_FMT = "%Y-%m-%d"

def add_reference(name, value):
    if name not in DICTS:
        raise KeyError(f"Нет такого справочника: {name}")
    
    # Проверка: если значение уже есть -> возвращаем False (выведется "уже есть")
    if value in DICTS[name]:
        return False
    
    # Добавляем только в память (множество)
    DICTS[name].add(value)
    return True

def make_shipment(shipment_id, date, product, volume, destination, transport, status):
    if product not in PRODUCTS:
        raise ValueError(f"Продукт не из справочника: {product}")
    if status not in STATUSES:
        raise ValueError(f"Статус не из справочника: {status}")
    if transport not in TRANSPORT:
        raise ValueError(f"Транспорт не из справочника: {transport}")
    if not (0 < volume <= 100_000):
        raise ValueError(f"Объём вне диапазона (0; 100000]: {volume}")

    return {
        "id": int(shipment_id),
        "date": date,
        "product": product,
        "volume": float(volume),
        "destination": destination.strip(),
        "transport": transport,
        "status": status,
    }
