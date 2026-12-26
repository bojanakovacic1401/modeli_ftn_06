from collections import Counter
from pathlib import Path

from rdflib import RDF, RDFS, Graph, Literal, Namespace, URIRef
from rdflib.namespace import XSD
from rdflib.term import Node

CIMS = Namespace("http://iec.ch/TC57/1999/rdf-schema-extensions-19990926#")
UML = Namespace("http://iec.ch/TC57/NonStandard/UML#")

BASE = "http://iec.ch/TC57/CIM100"

PROFILE_FILES = []
for path in sorted(Path(__file__).parent.glob("*.rdf")):
    PROFILE_FILES.append(str(path))

PRIMITIVES = {
    "Boolean": XSD.boolean,
    "Integer": XSD.integer,
    "Float": XSD.float,
    "Decimal": XSD.decimal,
    "Date": XSD.date,
    "DateTime": XSD.dateTime,
    "MonthDay": XSD.gMonthDay,
}


def local_name(uri) -> str:
    return str(uri).rsplit("#", 1)[-1]


class CIMProfile:
    def __init__(self, paths=()):
        self.load(paths)

    def load(self, paths) -> None:
        if isinstance(paths, str):
            paths = [paths]
        graph = Graph()
        for path in paths:
            graph.parse(path, format="xml", publicID=BASE)

        namespaces = Counter()
        for cim_class in graph.subjects(RDF.type, RDFS.Class):
            namespaces[str(cim_class).rpartition("#")[0] + "#"] += 1
        if paths and not namespaces:
            raise ValueError("No rdfs:Class found, this is not an RDFS profile")

        cim = BASE + "#"
        if namespaces:
            cim = namespaces.most_common(1)[0][0]

        self.graph = graph
        self._datatypes: dict[str, URIRef] | None = None
        self.cim = Namespace(cim)
        self.graph.bind("cim", self.cim)

    def classes(self) -> list[Node]:
        class_nodes = self.graph.subjects(RDF.type, RDFS.Class)
        return sorted(class_nodes, key=local_name)

    def stereotypes(self, resource: Node) -> list[str]:
        stereotype_nodes = self.graph.objects(resource, CIMS.stereotype)
        names = []
        for node in stereotype_nodes:
            names.append(local_name(node))
        return sorted(names)

    def concrete_classes(self) -> list[Node]:
        concrete = []
        for cim_class in self.classes():
            if self.is_concrete(cim_class):
                concrete.append(cim_class)
        return concrete

    def is_concrete(self, cim_class: Node) -> bool:
        return "concrete" in self.stereotypes(cim_class)

    def is_enumeration(self, cim_class: Node) -> bool:
        return "enumeration" in self.stereotypes(cim_class)

    def is_datatype(self, cim_class: Node) -> bool:
        for stereotype in self.stereotypes(cim_class):
            if stereotype.lower() == "cimdatatype":
                return True
        return False

    def own_properties(self, cim_class: Node) -> list[Node]:
        property_nodes = self.graph.subjects(RDFS.domain, cim_class)
        return sorted(property_nodes, key=local_name)

    def multiplicity(self, prop: Node) -> str:
        value = self.graph.value(prop, CIMS.multiplicity)
        if value is None:
            return "0..1"
        return local_name(value).removeprefix("M:")

    def is_many(self, prop: Node) -> bool:
        return self.multiplicity(prop).endswith("n")

    def inheritance_chain(self, cim_class: Node) -> list[Node]:
        chain = list(self.graph.transitive_objects(cim_class, RDFS.subClassOf))
        chain.reverse()
        return chain

    def all_properties(self, cim_class: Node) -> list[Node]:
        properties = []
        for ancestor in self.inheritance_chain(cim_class):
            properties.extend(self.own_properties(ancestor))
        return properties

    def property_kind(self, prop: Node) -> str:
        data_type = self.graph.value(prop, CIMS.dataType)
        if data_type is not None:
            if self.is_datatype(data_type):
                return "datatype"
            return "primitive"

        range_class = self.graph.value(prop, RDFS.range)
        if range_class is not None and self.is_enumeration(range_class):
            return "enumeration"
        return "association"

    def enumerations(self) -> list[Node]:
        enum_nodes = self.graph.subjects(CIMS.stereotype, UML.enumeration)
        return sorted(enum_nodes, key=local_name)

    def enum_values(self, enum_class: Node) -> list[Node]:
        value_nodes = self.graph.subjects(RDF.type, enum_class)
        return sorted(value_nodes, key=local_name)

    def xsd_type(self, data_type: Node) -> URIRef | None:
        if self.is_datatype(data_type):
            value_type = None
            for prop in self.own_properties(data_type):
                if local_name(prop).endswith(".value"):
                    value_type = self.graph.value(prop, CIMS.dataType)
            if value_type is None:
                return XSD.float
            data_type = value_type

        if str(data_type).startswith(str(XSD)):
            if data_type == XSD.string:
                return None
            return URIRef(data_type)
        return PRIMITIVES.get(local_name(data_type))

    def datatypes(self) -> dict[str, URIRef]:
        if self._datatypes is not None:
            return self._datatypes
        datatypes = {}
        for prop, data_type in self.graph.subject_objects(CIMS.dataType):
            xsd_type = self.xsd_type(data_type)
            if xsd_type is not None:
                datatypes[local_name(prop)] = xsd_type
        self._datatypes = datatypes
        return datatypes

    def apply_datatypes(self, data_graph: Graph) -> int:
        datatypes = self.datatypes()
        changes = []
        for subject, predicate, value in data_graph:
            if not isinstance(value, Literal) or value.datatype is not None:
                continue
            data_type = datatypes.get(local_name(predicate))
            if data_type is not None:
                changes.append((subject, predicate, value, Literal(str(value), datatype=data_type)))
        for subject, predicate, old_value, new_value in changes:
            data_graph.remove((subject, predicate, old_value))
            data_graph.add((subject, predicate, new_value))
        return len(changes)
