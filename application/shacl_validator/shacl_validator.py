from pyshacl import validate
from rdflib import RDF, RDFS, Graph, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.plugins.sparql.parser import parseQuery
from rdflib.plugins.sparql.parserutils import CompValue
from pyparsing import ParseResults

SH = Namespace("http://www.w3.org/ns/shacl#")


def _check_local_sparql(node) -> None:
    if isinstance(node, CompValue):
        if node.name in ("ServiceGraphPattern", "DatasetClause"):
            raise ValueError("External SERVICE and FROM clauses are not supported in SHACL")
        for child in node.values():
            _check_local_sparql(child)
    elif isinstance(node, (list, tuple, ParseResults)):
        for child in node:
            _check_local_sparql(child)


def load_shapes(shapes_turtle: str | bytes) -> Graph:
    graph = Graph().parse(data=shapes_turtle, format="turtle")
    shape_types = (SH.NodeShape, SH.PropertyShape)
    targets = (SH.targetClass, SH.targetNode, SH.targetSubjectsOf, SH.targetObjectsOf)
    if not (any((None, RDF.type, kind) in graph for kind in shape_types)
            or any((None, predicate, None) in graph for predicate in targets)):
        raise ValueError("No SHACL shape found")
    for predicate in (SH.select, SH.ask, SH.construct):
        for query in graph.objects(None, predicate):
            # parseQuery accepts prefix names without expanding them; SHACL
            # may supply those prefixes through sh:prefixes.
            parsed = parseQuery(str(query))
            for part in parsed:
                _check_local_sparql(part)
    return graph


def validate_graph(data_graph: Graph, shapes_graph: Graph) -> tuple[bool, str]:
    return _validate(data_graph, shapes_graph, meta_shacl=True)


def _validate(data_graph: Graph, shapes_graph: Graph, focus_nodes=None, use_shapes=None,
              meta_shacl=False) -> tuple[bool, str]:
    conforms, report_graph, report_text = validate(
        data_graph, shacl_graph=shapes_graph, focus_nodes=focus_nodes, use_shapes=use_shapes,
        meta_shacl=meta_shacl, advanced=False, js=False, do_owl_imports=False)
    if not isinstance(report_graph, Graph):
        raise ValueError(str(report_graph))
    return bool(conforms), str(report_text)


# Conservative subset of SHACL whose constraints depend on a focus node,
# its directly linked RDF values, and the values' types.
_LOCAL_PREDICATES = {
    SH.targetClass, SH.property, SH.path, SH.inversePath, SH.alternativePath,
    SH.nodeKind, SH["class"], SH.datatype, SH["in"], SH.minCount, SH.maxCount,
    SH.minLength, SH.maxLength, SH.minExclusive, SH.maxExclusive,
    SH.minInclusive, SH.maxInclusive, SH.lessThan, SH.lessThanOrEquals,
    SH.equals, SH.disjoint, SH.pattern, SH.flags, SH.message, SH.severity,
    SH.name, SH.description, SH.order,
}


def _one_hop(shapes: Graph, path) -> bool:
    if isinstance(path, URIRef):
        return True
    inverse = shapes.value(path, SH.inversePath)
    alternative = shapes.value(path, SH.alternativePath)
    if isinstance(inverse, URIRef):
        return True
    if alternative is not None:
        try:
            alternatives = list(Collection(shapes, alternative))
        except Exception:
            return False
        return bool(alternatives) and all(
            isinstance(part, URIRef) or isinstance(shapes.value(part, SH.inversePath), URIRef)
            for part in alternatives
        )
    return False


def _local_shapes(shapes: Graph) -> bool:
    if any(str(p).startswith(str(SH)) and p not in _LOCAL_PREDICATES
           for p in shapes.predicates()):
        return False
    return all(_one_hop(shapes, path) for path in shapes.objects(None, SH.path))


def validate_change(data_graph: Graph, shapes_graph: Graph, changes: list[Graph],
                    *, before: Graph | None = None, previous_valid: bool = False) -> tuple[bool, str]:
    """Validate local focus nodes only when a valid baseline and bounded SHACL
    paths prove it safe; otherwise validate the whole candidate graph.

    The old and new neighborhoods both matter for deletions/inverse paths.
    Global SPARQL, nested or unbounded paths and schema changes use full
    validation rather than risk ignoring an affected focus node.
    """
    changed = set()
    schema_changed = False
    for statements in changes:
        for subject, predicate, value in statements:
            changed.add(subject)
            if isinstance(value, URIRef) and predicate != RDF.type:
                changed.add(value)
            if predicate == RDFS.subClassOf:
                schema_changed = True
    if not previous_valid or before is None or schema_changed or not _local_shapes(shapes_graph):
        return _validate(data_graph, shapes_graph)
    focus = set(changed)
    for graph in (before, data_graph):
        for node in changed:
            focus.update(value for predicate, value in graph.predicate_objects(node)
                         if predicate != RDF.type and isinstance(value, URIRef))
            focus.update(subject for subject, predicate in graph.subject_predicates(node)
                         if predicate != RDF.type and isinstance(subject, URIRef))
    # With focus_nodes alone pySHACL intersects the list with each shape's
    # own target set. This also covers a newly added or removed rdf:type.
    return _validate(data_graph, shapes_graph, focus_nodes=sorted(focus, key=str))
