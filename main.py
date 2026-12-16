import argparse
import os
from models import make_shipment  # Оставляем только make_shipment, остальное убираем
from storage import Registry
from search import multi
from sorting import sort_ids, sort_by_keys
from report import table, summary, export_summary
from sorting import sort_by_keys, binary_search



def seed(reg):
    demo = [
        ("2026-10-05", "АИ-92", 2400, "НПЗ Омск", "жд", "доставлено"),
        ("2026-11-02", "ДТ", 5100, "Станция Войновка", "жд", "в пути"),
        ("2026-11-18", "АИ-95", 1800, "НПЗ Омск", "авто", "погрузка"),
        ("2026-11-20", "Мазут М-100", 7300, "Порт Приморск", "вода", "план"),
        ("2026-11-25", "СУГ", 900, "ТНС Челябинск", "авто", "план"),
    ]
    for date, product, volume, dest, transport, status in demo:
        reg.add(make_shipment(reg.next_id(), date, product, volume, dest, transport, status))


def ask(prompt):
    return input(prompt).strip()


def cmd_add(reg):
    try:
        rec = make_shipment(
            reg.next_id(),
            ask("Дата (ГГГГ-ММ-ДД): "),
            ask("Продукт (из справочника): "),
            float(ask("Объём, т: ") or 0),
            ask("Пункт назначения: "),
            ask("Транспорт (из справочника): "),
            ask("Статус (из справочника): "),
        )
        reg.add(rec)
        print(f"Добавлено id={rec['id']}")
    except (ValueError, KeyError) as exc:
        print(f"Ошибка: {exc}")


def cmd_delete(reg):
    try:
        sid = int(ask("ID для удаления: "))
    except ValueError:
        print("ID — целое число")
        return
    print("Удалено" if reg.delete(sid) else "такого ID нет")


def cmd_list_all(reg):
    ids = sort_by_keys(reg, reg.all_ids(), "date")
    print(table(reg, ids) if ids else "реестр пуст")
    print(f"записей: {len(ids)}")


# --- НОВАЯ КОМАНДА 8: Удаление значения из справочника ---
def cmd_remove_ref(reg):
    """Команда 8: удаление значения из справочника с защитой от ссылок."""
    name = ask("Справочник (products/statuses/transports): ").strip()
    if name not in ["products", "statuses", "transports"]:
        print("Неверное имя справочника")
        return

    value = ask("Значение для удаления: ").strip()
    ok, reason = reg.remove_reference(name, value)
    if ok:
        print(f"Значение '{value}' удалено из '{name}'.")
    else:
        print(f"Отказ: {reason}")



# --- НОВАЯ КОМАНДА 9: Редактирование записи ---
def cmd_edit_shipment(reg):
    """Команда 9: редактирование существующей отгрузки"""
    try:
        sid = int(ask("ID записи для редактирования: "))
    except ValueError:
        print("ID должен быть числом")
        return

    field = ask("Поле для изменения (product/status/destination/transport/date/volume): ").strip()
    if not field:
        print("Поле не указано")
        return

    new_value = ask("Новое значение: ").strip()
    
    # Для числовых полей делаем конвертацию, если нужно (упрощенно)
    if field == "volume":
        try:
            new_value = float(new_value)
        except ValueError:
            print("Объём должен быть числом")
            return

    try:
        reg.edit_shipment(sid, **{field: new_value})
        print(f"Запись {sid} обновлена: {field} = {new_value}")
    except KeyError as e:
        print(f"Ошибка: {e}")


def cmd_search(reg):
    print("Пустой критерий = не учитывать.")
    product = ask("Продукт: ").strip() or None
    dest = ask("Пункт назначения (подстрока): ").strip() or None
    status = ask("Статус: ").strip() or None
    d_from = ask("Дата с: ").strip() or None
    d_to = ask("Дата по: ").strip() or None

    vol_lo_raw = ask("Объём от (Enter = без ограничения): ").strip()
    vol_hi_raw = ask("Объём до (Enter = без ограничения): ").strip()

    vol_lo = float(vol_lo_raw) if vol_lo_raw else None
    vol_hi = float(vol_hi_raw) if vol_hi_raw else None

    ids = multi(reg, product=product, destination=dest, status=status,
                date_from=d_from, date_to=d_to, volume_lo=vol_lo, volume_hi=vol_hi)
    ids = sort_ids(reg, ids, "date")
    print(table(reg, ids) if ids else "ничего не найдено")
    print(f"записей: {len(ids)}")


def cmd_sort(reg):
    key = ask("Ключ (id/date/product/volume/destination/transport/status) [date]: ").strip() or "date"
    second = ask("Второй ключ (Enter = нет): ").strip() or None
    direction = ask("Направление (asc/desc) [asc]: ").strip() or "asc"

    keys = [key]
    if second:
        keys.append(second)

    try:
        ids = sort_by_keys(reg, reg.all_ids(), *keys, reverse=(direction == "desc"))
    except ValueError as exc:
        print(exc)
        return
    print(table(reg, ids))


def cmd_summary(reg):
    ids = reg.all_ids()
    if not ids:
        print("реестр пуст")
        return
    s = summary(reg, ids)
    print("Объём по продуктам, т:")
    for product, tons in sorted(s["volume_by_product"].items()):
        print(f"  {product:<12} {tons:.0f}")
    print("Объём по статусам, т:")
    for status, tons in sorted(s["volume_by_status"].items()):
        print(f"  {status:<12} {tons:.0f}")
    print(f"Уникальных пунктов назначения: {s['unique_destinations']}")
    total_p = sum(s["volume_by_product"].values())
    total_s = sum(s["volume_by_status"].values())
    print(f"Контрольное равенство: {total_p:g} = {total_s:g}")
    print(f"записей: {s['shipments']}") 

def cmd_export(reg):
    ids = reg.all_ids()
    if not ids:
        print("реестр пуст — экспорт отключён")
        return
    if export_summary(reg, ids):
        print("сводка записана в summary.json")
    else:
        print("не удалось записать сводку")


def cmd_edit(reg):
    try:
        sid = int(ask("ID записи: "))
    except ValueError:
        print("ID - целое число")
        return
    rec = reg.get(sid)
    if rec is None:
        print("запись не найдена")
        return
    fields = {}
    fields["date"] = ask(f"Дата [{rec['date']}]: ") or rec["date"]
    fields["product"] = ask(f"Продукт [{rec['product']}]: ") or rec["product"]
    vol = ask(f"Объём [{rec['volume']}]: ") or str(rec["volume"])
    fields["volume"] = float(vol)
    fields["destination"] = ask(f"Пункт назначения [{rec['destination']}]: ") or rec["destination"]
    fields["transport"] = ask(f"Транспорт [{rec['transport']}]: ") or rec["transport"]
    fields["status"] = ask(f"Статус [{rec['status']}]: ") or rec["status"]
    try:
        new_rec = make_shipment(sid, fields["date"], fields["product"], fields["volume"],
                                fields["destination"], fields["transport"], fields["status"])
    except (ValueError, KeyError) as exc:
        print(f"ошибка: {exc}")
        return
    reg.edit(sid, **{k: v for k, v in new_rec.items() if k != "id"})
    print("запись обновлена")

def cmd_add_reference(reg):
    name = ask("Справочник: ")
    value = ask("Значение: ")
    try:
        ok = reg.add_reference(name, value)
        print("добавлено" if ok else "такое значение уже есть")
    except KeyError as exc:
        print(f"ошибка: {exc}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true",
                    help="заполнить демо-набором при старте")
    ap.add_argument("--file", default="shipments.json")
    args = ap.parse_args()

    # ВАЖНО: Теперь Registry принимает 0 или 1 аргумент. 
    # Если нужно указать свой путь к shipments.json - передаем его.
    # Путь к dicts.json берется по умолчанию внутри Registry.
    reg = Registry(args.file)
    
    if args.demo and not reg.records:
        seed(reg)

    menu = {
        "1": (cmd_add, "Добавить отгрузку"),
        "2": (cmd_delete, "Удалить по ID"),
        "3": (cmd_list_all, "Реестр (все, сортировка по дате)"),
        "4": (cmd_search, "Поиск по критериям"),
        "5": (cmd_sort, "Сортировка"),
        "6": (cmd_summary, "Сводка"),
        "7": (cmd_add_reference, "Добавить значение в справочник"),
        "8": (cmd_remove_ref, "Удалить значение из справочника (защита от ссылок)"),
        "9": (cmd_edit_shipment, "Редактировать запись (ID + поле + значение)"),
        "0": (cmd_export, "Экспорт сводки (summary.json)"),
        "q": (None, "Выход"),
    }

    while True:
        print()
        for k, (_, label) in menu.items():
            print(f"{k}: {label}")

        choice = input(">\\> ").strip()

        if choice == "q":
            break

        entry = menu.get(choice)
        if entry is None:
            print("нет такой команды")
        else:
            fn, _ = entry
            if fn is not None:
                fn(reg)


if __name__ == "__main__":
    main()

