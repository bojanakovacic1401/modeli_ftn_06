from collections import defaultdict

from rdflib import Literal, RDF, RDFS, URIRef
from rdflib.term import Node

from application import store
from application.cim_profile.cim_profile import CIMS, local_name
from application.cim_profile.conformance import META_NAMESPACES, bounds


def _matches(node: Node, name: str) -> bool:
    return name in (str(node), local_name(node))


def _type(subject: URIRef) -> URIRef | None:
    # The FullModel header is metadata, not a CIM network resource.
    types = sorted(
        t for t in store.graph.objects(subject, RDF.type)
        if isinstance(t, URIRef) and not str(t).startswith(META_NAMESPACES)
    )
    return types[0] if types else None


def _is_resource(node: Node) -> bool:
    return isinstance(node, URIRef) and _type(node) is not None


def _subject(uid: str) -> URIRef | None:
    preferred = URIRef(f"{store.BASE_URI}#{uid}")
    if _is_resource(preferred):
        return preferred
    candidates = {
        node for node in store.graph.subjects(RDF.type, None)
        if _is_resource(node) and _matches(node, uid)
    }
    return next(iter(candidates)) if len(candidates) == 1 else None


def _kind(prop: Node, value: Node) -> str | None:
    if (prop, RDF.type, RDF.Property) in store.profile.graph:
        return store.profile.property_kind(prop)
    if isinstance(value, Literal):
        return "primitive"
    if _is_resource(value):
        return "association"
    return None


def _inverse(prop: Node) -> Node | None:
    return store.profile.graph.value(prop, CIMS.inverseRoleName)


def _associated(subject: URIRef) -> dict[Node, set[URIRef]]:
    associations = defaultdict(set)
    for prop, target in store.graph.predicate_objects(subject):
        if prop != RDF.type and _kind(prop, target) == "association" and _is_resource(target):
            associations[prop].add(target)
    for source, prop in store.graph.subject_predicates(subject):
        if prop == RDF.type or not _is_resource(source) or _kind(prop, subject) != "association":
            continue
        inverse = _inverse(prop)
        if inverse is not None:
            associations[inverse].add(source)
    return associations


def _selected(prop: Node, properties: list[str]) -> bool:
    name = local_name(prop)
    return not properties or any(
        _matches(prop, selected) or name.rsplit(".", 1)[-1] == selected
        for selected in properties
    )


def _pack(prop: Node, values: set[Node], kind: str):
    result = []
    for value in sorted(values, key=lambda node: (str(node), str(getattr(node, "datatype", "")))):
        if kind in ("primitive", "datatype") and isinstance(value, Literal):
            python_value = value.toPython()
            # Standard JSON supports these types directly; use the lexical form
            # for date/time, Decimal and other RDF primitive types.
            result.append(python_value if isinstance(python_value, (str, int, float, bool)) else str(value))
        else:
            result.append(local_name(value))
    try:
        _, upper = bounds(store.profile.multiplicity(prop))
        many = upper is None or upper > 1
    except ValueError:
        many = False
    return result if many or len(result) > 1 else result[0]


def _describe(subject: URIRef, properties: list[str] | None = None) -> dict:
    selected = properties or []
    resource = {
        "uid": local_name(subject),
        "type": local_name(_type(subject)),
        "attributes": {},
        "associations": {},
        "enumerations": {},
    }

    values = defaultdict(set)
    for prop, value in store.graph.predicate_objects(subject):
        if prop == RDF.type or not _selected(prop, selected):
            continue
        kind = _kind(prop, value)
        if kind in ("primitive", "datatype", "enumeration"):
            values[(prop, kind)].add(value)
    for (prop, kind), entries in sorted(values.items(), key=lambda pair: str(pair[0][0])):
        category = "enumerations" if kind == "enumeration" else "attributes"
        resource[category][local_name(prop)] = _pack(prop, entries, kind)

    for prop, targets in sorted(_associated(subject).items(), key=lambda pair: str(pair[0])):
        if _selected(prop, selected):
            resource["associations"][local_name(prop)] = _pack(prop, targets, "association")
    return resource


def get_values(uid: str) -> dict | None:
    with store.lock:
        subject = _subject(uid)
        return _describe(subject) if subject is not None else None


def get_extent_values(uid: str) -> list[dict] | None:
    with store.lock:
        subject = _subject(uid)
        if subject is not None:
            # An existing UID selects its own concrete type.
            types = {_type(subject)}
        else:
            # Also accept a CIM class name, e.g. ConductingEquipment.
            # Include instances of its subclass(es).
            classes = set(store.profile.classes()) | {
                t for t in store.graph.objects(None, RDF.type)
                if isinstance(t, URIRef) and not str(t).startswith(META_NAMESPACES)
            }
            matches = [c for c in classes if _matches(c, uid)]
            if len(matches) != 1:
                return None
            cls = matches[0]
            types = {cls} | set(store.profile.graph.transitive_subjects(RDFS.subClassOf, cls))

        instances = {
            subject for cim_class in types for subject in store.graph.subjects(RDF.type, cim_class)
            if _is_resource(subject)
        }
        return [_describe(subject) for subject in sorted(instances)]


def get_related_values(uid: str) -> list[dict] | None:
    with store.lock:
        subject = _subject(uid)
        if subject is None:
            return None
        linked = set()
        for targets in _associated(subject).values():
            linked.update(targets)
        # Include references without an explicitly declared inverse as well.
        for source, prop in store.graph.subject_predicates(subject):
            if prop != RDF.type and _is_resource(source) and _kind(prop, subject) == "association":
                linked.add(source)
        linked.discard(subject)
        return [_describe(node) for node in sorted(linked)]


def _association_roles(name: str) -> set[Node]:
    properties = set(store.profile.graph.subjects(RDF.type, RDF.Property))
    properties.update(store.graph.predicates())
    matching = set()
    for prop in properties:
        if prop == RDF.type or not _matches(prop, name):
            continue
        if (prop, RDF.type, RDF.Property) in store.profile.graph:
            if store.profile.property_kind(prop) != "association":
                continue
        elif not any(_is_resource(target) for target in store.graph.objects(None, prop)):
            continue
        matching.add(prop)
        inverse = _inverse(prop)
        if inverse is not None:
            matching.add(inverse)
    return matching


def _follow(nodes: set[URIRef], association: str) -> set[URIRef]:
    linked = set()
    # A step follows both physical directions of a CIM association.
    # The two role names are equivalent for traversal.
    for prop in _association_roles(association):
        for node in nodes:
            linked.update(store.graph.objects(node, prop))
            linked.update(store.graph.subjects(prop, node))
    return {node for node in linked if _is_resource(node)}


def get_descendent_values(
    sources: list[str], path: list[str], tail: list[str], properties: list[str]
) -> list[dict]:
    with store.lock:
        nodes = {node for uid in sources if (node := _subject(uid)) is not None}
        for association in path:
            nodes = _follow(nodes, association)

        # The path is followed in order. The tail is then traversed
        # repeatedly with all its roles until no new resources are found.
        found = set(nodes)
        frontier = set(nodes)
        while tail and frontier:
            next_nodes = set()
            for association in tail:
                next_nodes.update(_follow(frontier, association))
            frontier = next_nodes - found
            found.update(frontier)

        return [_describe(node, properties) for node in sorted(found)]
