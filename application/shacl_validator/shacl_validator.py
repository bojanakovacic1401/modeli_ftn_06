from pyshacl import validate
from rdflib import RDF, Graph, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.plugins.sparql.parser import parseQuery
from rdflib.plugins.sparql.parserutils import CompValue
from pyparsing import ParseResults
from rdflib.term import Node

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


def _path_length(shapes: Graph, path: Node) -> int:
    if (path, RDF.first, None) not in shapes:
        return 1
    length = 0
    for step in Collection(shapes, path):
        length += _path_length(shapes, step)
    return length


def _shape_depth(shapes: Graph, shape: Node) -> int:
    depth = 0
    for prop in shapes.objects(shape, SH.property):
        length = _path_length(shapes, shapes.value(prop, SH.path))
        for nested in shapes.objects(prop, SH.node):
            length += _shape_depth(shapes, nested)
        depth = max(depth, length)
    return depth


def _shapes_depth(shapes: Graph) -> int:
    depth = 0
    for shape in shapes.subjects(RDF.type, SH.NodeShape):
        depth = max(depth, _shape_depth(shapes, shape))
    return depth


def _has_sparql(shapes: Graph, shape: Node) -> bool:
    if (shape, SH.sparql, None) in shapes:
        return True
    for prop in shapes.objects(shape, SH.property):
        if (prop, SH.sparql, None) in shapes:
            return True
    return False


def _split_shapes(shapes: Graph) -> tuple[list[Node], list[Node]]:
    path_shapes: list[Node] = []
    sparql_shapes: list[Node] = []
    for shape in shapes.subjects(RDF.type, SH.NodeShape):
        if _has_sparql(shapes, shape):
            sparql_shapes.append(shape)
        else:
            path_shapes.append(shape)
    return path_shapes, sparql_shapes


def _neighbourhood(graph: Graph, nodes: set[Node], links: int) -> set[Node]:
    found: set[Node] = set(nodes)
    newly_found: set[Node] = set(nodes)
    for _ in range(links):
        next_nodes: set[Node] = set()
        for node in newly_found:
            for prop, value in graph.predicate_objects(node):
                if prop != RDF.type and isinstance(value, URIRef):
                    next_nodes.add(value)
            for subject in graph.subjects(None, node):
                next_nodes.add(subject)
        newly_found = next_nodes.difference(found)
        found.update(newly_found)
    return found


def _targets(data_graph: Graph, shapes: Graph, shape: Node) -> set[Node]:
    found: set[Node] = set(shapes.objects(shape, SH.targetNode))
    for cim_class in shapes.objects(shape, SH.targetClass):
        found.update(data_graph.subjects(RDF.type, cim_class))
    for prop in shapes.objects(shape, SH.targetSubjectsOf):
        found.update(data_graph.subjects(prop, None))
    for prop in shapes.objects(shape, SH.targetObjectsOf):
        found.update(data_graph.objects(None, prop))
    return found


def validate_change(data_graph: Graph, shapes_graph: Graph, changes: list[Graph]) -> tuple[bool, str]:
    changed: set[Node] = set()
    for statements in changes:
        for subject, _, value in statements:
            changed.add(subject)
            if isinstance(value, URIRef):
                changed.add(value)
    focus = _neighbourhood(data_graph, changed, _shapes_depth(shapes_graph))

    path_shapes, sparql_shapes = _split_shapes(shapes_graph)
    reports: list[str] = []
    for shape in path_shapes:
        shape_focus = focus.intersection(_targets(data_graph, shapes_graph, shape))
        if shape_focus:
            conforms, report = _validate(data_graph, shapes_graph, list(shape_focus), [shape])
            if not conforms:
                reports.append(report)
    if sparql_shapes:
        conforms, report = _validate(data_graph, shapes_graph, use_shapes=sparql_shapes)
        if not conforms:
            reports.append(report)
    return len(reports) == 0, "\n".join(reports)
