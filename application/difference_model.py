"""Read and apply CIMXML DifferenceModel files without mutating the source on checks."""
import xml.etree.ElementTree as ET
from datetime import datetime
from urllib.parse import urljoin

from rdflib import RDF, Graph, URIRef, BNode
from application.cim_profile.cim_profile import local_name

DM = "http://iec.ch/TC57/61970-552/DifferenceModel/1#"
MD = "http://iec.ch/TC57/61970-552/ModelDescription/1#"
RDF_NS = str(RDF)
XML_BASE = "{http://www.w3.org/XML/1998/namespace}base"


def _identifier(element, base, attribute="about"):
    if element is None:
        return None
    value = element.get("{" + RDF_NS + "}" + attribute)
    if value is None and attribute == "about":
        rdf_id = element.get("{" + RDF_NS + "}ID")
        value = "#" + rdf_id if rdf_id else None
    return urljoin(base, value) if value and value.strip() else None


class DifferenceModel:
    def __init__(self) -> None:
        self.id: str | None = None
        self.created: str | None = None
        self.description: str | None = None
        self.supersedes: str | None = None
        self.preconditions = Graph()
        self.forward = Graph()
        self.reverse = Graph()

    def load(self, file, base_uri: str) -> None:
        root = ET.parse(file).getroot()
        if root.tag != "{" + RDF_NS + "}RDF":
            raise ValueError("Expected rdf:RDF root")
        headers = root.findall("{" + DM + "}DifferenceModel")
        if len(headers) != 1:
            raise ValueError("Expected exactly one dm:DifferenceModel element")
        header = headers[0]
        base = urljoin(urljoin(base_uri, root.get(XML_BASE, "")), header.get(XML_BASE, ""))
        supersedes = header.findall("{" + MD + "}Model.Supersedes")
        if len(supersedes) > 1:
            raise ValueError("Expected at most one md:Model.Supersedes")
        self.id = _identifier(header, base)
        self.created = header.findtext("{" + MD + "}Model.created")
        self.description = header.findtext("{" + MD + "}Model.description")
        self.supersedes = _identifier(supersedes[0], base, "resource") if supersedes else None
        self.preconditions = _statements(header, "preconditions", base)
        self.forward = _statements(header, "forwardDifferences", base)
        self.reverse = _statements(header, "reverseDifferences", base)

    def check_header(self) -> list[str]:
        errors = []
        if not self.id:
            errors.append("Header has no rdf:about or rdf:ID")
        if not self.created:
            errors.append("Header has no md:Model.created")
        else:
            try:
                datetime.fromisoformat(self.created.replace("Z", "+00:00"))
            except ValueError:
                errors.append("Header md:Model.created must be an ISO datetime")
        if not self.supersedes:
            errors.append("Header has no md:Model.Supersedes")
        if self.id and self.id == self.supersedes:
            errors.append("Difference ID must differ from supersedes")
        if not self.forward and not self.reverse:
            errors.append("Difference model contains no changes")
        if set(self.forward) & set(self.reverse):
            errors.append("Forward and reverse differences must not overlap")
        return errors

    def check_forward(self, graph: Graph, version: str | None) -> list[str]:
        errors = self.check_header()
        if not version:
            errors.append("No identifiable FullModel is loaded")
        if self.supersedes != version:
            errors.append(f"Header supersedes {self.supersedes}, but the current version is {version}")
        errors.extend(_missing(self.preconditions, graph, "Precondition not met"))
        errors.extend(_missing(self.reverse, graph, "Triple to remove not found"))
        errors.extend(_present(self.forward, graph, "Triple to add already exists"))
        return errors

    def check_reverse(self, graph: Graph, version: str | None) -> list[str]:
        errors = self.check_header()
        if self.id != version:
            errors.append(f"{self.id} is not the current version {version}")
        errors.extend(_missing(self.forward, graph, "Triple to remove not found"))
        errors.extend(_present(self.reverse, graph, "Triple to restore already exists"))
        return errors

    def apply_forward(self, graph: Graph) -> None:
        for triple in self.reverse:
            graph.remove(triple)
        for triple in self.forward:
            graph.add(triple)

    def apply_reverse(self, graph: Graph) -> None:
        for triple in self.forward:
            graph.remove(triple)
        for triple in self.reverse:
            graph.add(triple)


def _statements(header: ET.Element, block_name: str, base_uri: str) -> Graph:
    graph = Graph()
    blocks = header.findall("{" + DM + "}" + block_name)
    if len(blocks) > 1:
        raise ValueError(f"Duplicate DM block {block_name}")
    if not blocks:
        return graph
    block = blocks[0]
    wrapper = ET.Element("{" + RDF_NS + "}RDF")
    wrapper.set(XML_BASE, urljoin(base_uri, block.get(XML_BASE, "")))
    wrapper.extend(block)
    parsed = Graph().parse(data=ET.tostring(wrapper), format="xml", publicID=base_uri)
    # Accept RDF/XML descriptions (the starter project's form) and explicit
    # rdf:Statement reification. Reification metadata is not model data.
    statements = set(parsed.subjects(RDF.type, RDF.Statement))
    for statement in statements:
        parts = [list(parsed.objects(statement, role))
                 for role in (RDF.subject, RDF.predicate, RDF.object)]
        if any(len(part) != 1 for part in parts):
            raise ValueError(f"Malformed rdf:Statement in {block_name}")
        graph.add(tuple(part[0] for part in parts))
    for triple in parsed:
        if triple[0] not in statements:
            graph.add(triple)
    # SQL-like updates need stable resource identifiers to be reversible.
    for s, p, o in graph:
        if not isinstance(s, URIRef) or not isinstance(p, URIRef) or isinstance(o, BNode):
            raise ValueError(f"Blank-node differences are unsupported in {block_name}")
    return graph


def _missing(statements: Graph, graph: Graph, reason: str) -> list[str]:
    return [_message(reason, triple) for triple in sorted(statements, key=lambda t: tuple(map(str, t)))
            if triple not in graph]


def _present(statements: Graph, graph: Graph, reason: str) -> list[str]:
    return [_message(reason, triple) for triple in sorted(statements, key=lambda t: tuple(map(str, t)))
            if triple in graph]


def _message(reason, triple) -> str:
    return reason + ": " + " ".join(local_name(part) for part in triple)
