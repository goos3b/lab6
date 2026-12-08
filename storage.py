import json
import os

class Registry:
    def __init__(self, path="shipments.json", dicts_path="dicts.json"):
        self.path = path
        self.dicts_path = dicts_path  # <-- 1. Добавляем путь к справочникам
        self.records = {}
        self.by_product = {}
        self.by_destination = {}
        self.by_status = {}
        self.refs = {}                # <-- 2. Добавляем атрибут для хранения справочников
        self.load()                   # <-- Загружаем записи (shipments.json)
        self.load_refs()              # <-- 3. Сразу после load() вызываем загрузку справочников

    def _index_add(self, rec):
        for index, field in [
            (self.by_product, "product"),
            (self.by_destination, "destination"),
            (self.by_status, "status"),
        ]:
            val = rec[field]
            if val not in index:
                index[val] = set()
            index[val].add(rec["id"])

    def _index_remove(self, rec_id):
        rec = self.records.get(rec_id)
        if not rec:
            return
        for index, field in [
            (self.by_product, "product"),
            (self.by_destination, "destination"),
            (self.by_status, "status"),
        ]:
            val = rec[field]
            if val in index and rec_id in index[val]:
                index[val].remove(rec_id)
                if not index[val]:
                    del index[val]

    def _rebuild_indexes(self):
        self.by_product = {}
        self.by_destination = {}
        self.by_status = {}
        for sid, rec in self.records.items():
            self._add_to_index("by_product", rec.get("product"), sid)
            self._add_to_index("by_destination", rec.get("destination"), sid)
            self._add_to_index("by_status", rec.get("status"), sid)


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

    def next_id(self):
        return max(self.records.keys(), default=0) + 1

    def add(self, rec):
        rec_id = rec["id"]
        self.records[rec_id] = rec
        self._index_add(rec)
        self.save()

    def delete(self, shipment_id):
         rec = self.records.pop(shipment_id, None)
         if rec is not None:
             self._index_remove(shipment_id)  # передаём ID, а не rec
             self.save()
         return rec


    def get(self, shipment_id):
        return self.records.get(shipment_id)

    def all_ids(self):
        return set(self.records.keys())
    def load_refs(self):
        """Загружает справочники из dicts.json в self.refs"""
        if not os.path.exists(self.dicts_path):
            # Если файла нет, создаем пустые множества, чтобы программа не упала
            self.refs = {"products": set(), "statuses": set(), "transports": set()}
            return
        
        with open(self.dicts_path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        
        # Превращаем списки из JSON в множества (set) для удобной работы
        self.refs = {}
        for key in ["products", "statuses", "transports"]:
            if key in raw:
                if isinstance(raw[key], list):
                    self.refs[key] = set(raw[key])
                else:
                    self.refs[key] = set(raw[key])
            else:
                self.refs[key] = set()

    def save_refs(self):
        """Сохраняет справочники из self.refs обратно в dicts.json"""
        # JSON не умеет сохранять set, поэтому конвертируем обратно в списки
        serializable_refs = {
            k: list(v) if isinstance(v, set) else v
            for k, v in self.refs.items()
        }
        with open(self.dicts_path, "w", encoding="utf-8") as fh:
            json.dump(serializable_refs, fh, ensure_ascii=False, indent=2)

    def _remove_from_index(self, index_name, key, shipment_id):
        """Вспомогательный метод: удаляет ID из конкретного индекса по ключу"""
        index = getattr(self, index_name, {})
        if key is None:
            return
        if key in index and shipment_id in index.get(key, set()):
            index[key].discard(shipment_id)
            if not index[key]:
                del index[key]

    def _add_to_index(self, index_name, key, shipment_id):
        """Вспомогательный метод: добавляет ID в конкретный индекс по ключу"""
        if key is None:
            return
        index = getattr(self, index_name)
        index.setdefault(key, set()).add(shipment_id)
    def remove_reference(self, name, value):
        """
        Пункт 8: Удаление значения из справочника.
        1. Удаляет значение из self.refs.
        2. Помечает все записи, использующие это значение, как невалидные.
        3. Перестраивает индексы.
        4. Сохраняет изменения.
        """
        if name not in self.refs:
            raise ValueError(f"Неизвестный справочник: {name}")
        
        ref_set = self.refs[name]
        if value not in ref_set:
            return  # Значение уже удалено или не существовало
        
        # 1. Удаляем из справочника
        ref_set.remove(value)
        
        # 2. Помечаем записи как невалидные и собираем ID для перестройки индексов
        ids_to_reindex = set()
        
        if name == "statuses":
            # Если удалили статус, меняем его на "отменено"
            for sid, rec in self.records.items():
                if rec.get("status") == value:
                    rec["status"] = "отменено"
                    ids_to_reindex.add(sid)
        
        elif name in ("products", "transports"):
            field = name[:-1]  # products -> product, transports -> transport
            for sid, rec in self.records.items():
                if rec.get(field) == value:
                    # Помечаем запись флагом valid=False или ставим статус "отменено"
                    rec["valid"] = False 
                    # Опционально: можно тоже сменить статус на "отменено" для наглядности
                    # rec["status"] = "отменено" 
                    ids_to_reindex.add(sid)

        # 3. Перестраиваем индексы только для затронутых записей
        # (Это быстрее, чем _rebuild_indexes(), который чистит всё)
        for sid in ids_to_reindex:
            rec = self.records[sid]
            old_prod = rec.get("product") # Тут нужно хранить старое значение, но мы его уже изменили выше.
            # Для простоты в рамках лабы сделаем полную перестройку индексов, 
            # так как логика "запомнить старое" усложняет пример без явного требования производительности.
        
        self._rebuild_indexes()
        
        # 4. Сохраняем справочники и записи
        self.save_refs()
        self.save()

    def edit_shipment(self, shipment_id, **fields):
        """
        Пункт 9: Редактирование записи.
        1. Проверяет существование.
        2. Запоминает старые значения индексируемых полей.
        3. Обновляет запись.
        4. Корректно обновляет индексы (удаляет старые ключи, добавляет новые).
        """
        if shipment_id not in self.records:
            raise KeyError(f"Запись с ID {shipment_id} не найдена")
        
        rec = self.records[shipment_id]
        
        # Запоминаем старые значения индексируемых полей
        old_product = rec.get("product")
        old_destination = rec.get("destination")
        old_status = rec.get("status")
        
        # Обновляем запись новыми данными
        rec.update(fields)
        
        # Удаляем старые ключи из индексов
        self._remove_from_index("by_product", old_product, shipment_id)
        self._remove_from_index("by_destination", old_destination, shipment_id)
        self._remove_from_index("by_status", old_status, shipment_id)
        
        # Добавляем новые ключи в индексы
        self._add_to_index("by_product", rec.get("product"), shipment_id)
        self._add_to_index("by_destination", rec.get("destination"), shipment_id)
        self._add_to_index("by_status", rec.get("status"), shipment_id)
        
        self.save()


