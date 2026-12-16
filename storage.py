import json
import os

import models
from models import make_shipment


class Registry:
    def __init__(self, path="shipments.json", dicts_path="dicts.json"):
        self.path = path
        self.dicts_path = dicts_path
        self.records = {}
        self.by_product = {}
        self.by_destination = {}
        self.by_status = {}
        self.by_transport = {}          # индекс по транспорту — без него remove_reference("transports", ...) падает
        self.refs = {}
        self.load()
        self.load_refs()

    # ---------- индексы ----------

    def _index_add(self, rec):
        for index, field in [
            (self.by_product, "product"),
            (self.by_destination, "destination"),
            (self.by_status, "status"),
            (self.by_transport, "transport"),
        ]:
            val = rec.get(field)
            if val is None:
                continue
            index.setdefault(val, set()).add(rec["id"])

    def _index_remove(self, rec_id):
        rec = self.records.get(rec_id)   # сюда передаётся ТОЛЬКО id, не словарь
        if rec is None:
            return
        for index, field in [
            (self.by_product, "product"),
            (self.by_destination, "destination"),
            (self.by_status, "status"),
            (self.by_transport, "transport"),
        ]:
            val = rec.get(field)
            if val in index and rec_id in index[val]:
                index[val].remove(rec_id)
                if not index[val]:
                    del index[val]

    def _rebuild_indexes(self):
        self.by_product = {}
        self.by_destination = {}
        self.by_status = {}
        self.by_transport = {}
        for sid, rec in self.records.items():
            self._add_to_index("by_product", rec.get("product"), sid)
            self._add_to_index("by_destination", rec.get("destination"), sid)
            self._add_to_index("by_status", rec.get("status"), sid)
            self._add_to_index("by_transport", rec.get("transport"), sid)

    def _remove_from_index(self, index_name, key, shipment_id):
        """Удаляет ID из конкретного индекса по ключу"""
        if key is None:
            return
        index = getattr(self, index_name, None)
        if index is None:
            return
        if key in index and shipment_id in index[key]:
            index[key].discard(shipment_id)
            if not index[key]:
                del index[key]

    def _add_to_index(self, index_name, key, shipment_id):
        """Добавляет ID в конкретный индекс по ключу"""
        if key is None:
            return
        index = getattr(self, index_name)
        index.setdefault(key, set()).add(shipment_id)

    # ---------- CRUD ----------

    def next_id(self):
        return max(self.records.keys(), default=0) + 1

    def add(self, rec):
        self.records[rec["id"]] = rec
        self._index_add(rec)
        self.save()

    def edit_shipment(self, shipment_id, **fields):
        """
        Пункт 9: Редактирование записи.
        1. Проверяет существование.
        2. Валидирует новые значения через make_shipment (как требует шаг 3.2).
        3. Обновляет запись.
        4. Корректно обновляет индексы (старые ключи — убрать, новые — добавить).
        """
        if shipment_id not in self.records:
            return False

        rec = self.records[shipment_id]

        # Валидация кандидата ДО изменения записи и индексов
        candidate = dict(rec)
        candidate.update(fields)
        make_shipment(candidate["id"], candidate["date"], candidate["product"],
                      candidate["volume"], candidate["destination"],
                      candidate["transport"], candidate["status"])

        old_product = rec.get("product")
        old_destination = rec.get("destination")
        old_status = rec.get("status")

        rec.update(fields)

        self._remove_from_index("by_product", old_product, shipment_id)
        self._remove_from_index("by_destination", old_destination, shipment_id)
        self._remove_from_index("by_status", old_status, shipment_id)
        self._add_to_index("by_product", rec.get("product"), shipment_id)
        self._add_to_index("by_destination", rec.get("destination"), shipment_id)
        self._add_to_index("by_status", rec.get("status"), shipment_id)

        self.save()
        return True

    edit = edit_shipment   # псевдоним: контракт шага 3.2 требует имя edit

    
    def delete(self, shipment_id):
        rec = self.records.pop(shipment_id, None)
        if rec is None:
            return False
        # чистим индексы по значениям УДАЛЁННОЙ записи, пока они у нас в руках
        self._remove_from_index("by_product", rec.get("product"), shipment_id)
        self._remove_from_index("by_destination", rec.get("destination"), shipment_id)
        self._remove_from_index("by_status", rec.get("status"), shipment_id)
        self._remove_from_index("by_transport", rec.get("transport"), shipment_id)
        self.save()
        return True


    def get(self, shipment_id):
        return self.records.get(shipment_id)

    def all_ids(self):
        return set(self.records.keys())

    # ---------- справочники ----------

    def load_refs(self):
        """Загружает справочники из dicts.json в self.refs"""
        if not os.path.exists(self.dicts_path):
            self.refs = {"products": set(), "statuses": set(), "transports": set()}
            return
        with open(self.dicts_path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        self.refs = {}
        for key, val in raw.items():
            self.refs[key] = set(val) if isinstance(val, list) else val
        for key in ("products", "statuses", "transports"):
            self.refs.setdefault(key, set())

    def save_refs(self):
        """Сохраняет справочники из self.refs обратно в dicts.json"""
        serializable_refs = {
            k: sorted(v) if isinstance(v, set) else v
            for k, v in self.refs.items()
        }
        with open(self.dicts_path, "w", encoding="utf-8") as fh:
            json.dump(serializable_refs, fh, ensure_ascii=False, indent=2)

    def add_reference(self, name, value):
        """Добавляет значение в справочник через models. Возвращает False, если уже есть."""
        ok = models.add_reference(name, value)
        self.load_refs()
        return ok



    def remove_reference(self, name, value):
        """Удаление значения из справочника с защитой от ссылок.
        Возвращает (ok, reason): ok=False, если значение используется записями."""
        if name not in self.refs:
            raise ValueError(f"Неизвестный справочник: {name}")

        # Перечитываем справочники с диска: значение могло быть добавлено
        # через models.add_reference уже после создания реестра
        self.load_refs()
        ref_set = self.refs[name]

        in_models = False
        if name == "products" and hasattr(models, "PRODUCTS"):
            in_models = value in models.PRODUCTS
        if value not in ref_set and not in_models:
            return False, "значения нет в справочнике"

        index_name = {"statuses": "by_status", "products": "by_product",
                      "transports": "by_transport"}[name]
        index = getattr(self, index_name)
        used = index.get(value, set())
        if used:  # есть записи с этим значением — отказ, записи не трогаем
            return False, f"значение используется: {index_name}: {len(used)} записей"

        ref_set.discard(value)
        # синхронизируем models: там свой снимок справочников
        if name == "products" and hasattr(models, "PRODUCTS"):
            try:
                models.PRODUCTS.remove(value)
            except (KeyError, ValueError):
                pass
        self.save_refs()
        return True, ""

    # ---------- файлы ----------

    def load(self):
        if not os.path.exists(self.path):
            return
        with open(self.path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        self.records = {int(k): v for k, v in raw.items()}
        self._rebuild_indexes()

    def save(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(self.records, fh, ensure_ascii=False, indent=2)
