from rdflib import URIRef

from application import reports_cache, store
from application.cim_profile.cim_profile import local_name

# Count the instances of each explicitly typed CIM class.
TYPE_COUNTS = """
    SELECT ?type (COUNT(DISTINCT ?resource) AS ?count)
    WHERE {
        ?resource a ?type .
        FILTER(STRSTARTS(STR(?type), STR(cim:)))
    }
    GROUP BY ?type
    ORDER BY DESC(?count) ?type
"""

# Find names shared by more than one resource.
DUPLICATE_NAMES = """
    SELECT ?name (COUNT(DISTINCT ?resource) AS ?count)
           (GROUP_CONCAT(DISTINCT STR(?resource); separator="|") AS ?resources)
    WHERE {
        ?resource a ?type ;
                  cim:IdentifiedObject.name ?name .
        FILTER(STRSTARTS(STR(?type), STR(cim:)))
    }
    GROUP BY ?name
    HAVING (COUNT(DISTINCT ?resource) > 1)
    ORDER BY DESC(?count) ?name
"""

# FTN_6: terminals belonging to conducting equipment (power transformers).
# Accept either CIM association role; DISTINCT avoids counting a link twice
# if the RDF file contains both directions.
CHILDREN_COUNTS = """
    SELECT ?parent ?type ?name (COUNT(DISTINCT ?child) AS ?count)
           (GROUP_CONCAT(DISTINCT STR(?child); separator="|") AS ?children)
    WHERE {
        ?child a cim:Terminal ;
               (cim:Terminal.ConductingEquipment|^cim:ConductingEquipment.Terminals) ?parent .
        ?parent a ?type .
        FILTER(STRSTARTS(STR(?type), STR(cim:)))
        OPTIONAL { ?parent cim:IdentifiedObject.name ?name . }
    }
    GROUP BY ?parent ?type ?name
    ORDER BY DESC(?count) ?parent ?type ?name
"""


REPORTS = {
    "type-counts": TYPE_COUNTS,
    "duplicate-names": DUPLICATE_NAMES,
    "children-counts": CHILDREN_COUNTS,
}


def _to_item(row) -> dict:
    item = {}
    for name, value in row.asdict().items():
        if name in ("resources", "children"):
            item[name] = sorted({local_name(uri) for uri in str(value).split("|") if uri})
        elif isinstance(value, URIRef):
            item[name] = local_name(value)
        else:
            item[name] = value.toPython()
    return item


def get_report(name: str, limit: int, offset: int) -> tuple[list[dict], int] | None:
    if name not in REPORTS:
        return None
    if not 1 <= limit <= 1000 or offset < 0:
        raise ValueError("Invalid pagination")
    with store.lock:
        version = store.version()
        items = reports_cache.get(version, name)
        if items is None:
            results = store.graph.query(REPORTS[name], initNs={"cim": store.profile.cim})
            items = [_to_item(row) for row in results]
            reports_cache.put(version, name, items)
        return items[offset:offset + limit], len(items)
