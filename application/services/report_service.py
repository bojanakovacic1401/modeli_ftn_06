from rdflib import URIRef

from application import reports_cache, store
from application.cim_profile.cim_profile import local_name

# Za svaku klasu prikaži broj njenih instanci (?type, ?count), sortirano od najvećeg.
TYPE_COUNTS = """
    # TODO
"""

# Prikaži imena koja ima više resursa, koliko ih je i koji su to resursi (?name, ?count, ?resources).
DUPLICATE_NAMES = """
    # TODO
"""

# Izaberi jednu vezu iz svog profila kod koje više resursa pokazuje na jedan (npr. Terminal.ConductingEquipment,
# PowerTransformerEnd.PowerTransformer, RegularTimePoint.IntervalSchedule i sl.)
# Za svaki resurs na koji se pokazuje prikaži tip, ime, broj resursa koji pokazuju na njega i same te resurse
# (?parent, ?type, ?name, ?count, ?children).
CHILDREN_COUNTS = """
    # TODO
"""


# ime izveštaja -> upit
REPORTS = {
    "type-counts": TYPE_COUNTS,
    "duplicate-names": DUPLICATE_NAMES,
    "children-counts": CHILDREN_COUNTS,
}


def _to_item(row) -> dict:
    item = {}
    for name, value in row.asdict().items():
        if isinstance(value, URIRef):
            item[name] = local_name(value)
        else:
            item[name] = value.toPython()
    return item


def get_report(name: str, limit: int, offset: int) -> tuple[list[dict], int] | None:
    if name not in REPORTS:
        return None
    with store.lock:
        version = store.version()
        items = reports_cache.get(version, name)
        if items is None:
            items = []
            for row in store.graph.query(REPORTS[name]):
                items.append(_to_item(row))
            reports_cache.put(version, name, items)
    return items[offset:offset + limit], len(items)
