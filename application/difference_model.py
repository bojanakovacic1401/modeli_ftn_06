import xml.etree.ElementTree as ET

from rdflib import Graph

from application.cim_profile.cim_profile import local_name

DM = "http://iec.ch/TC57/61970-552/DifferenceModel/1#"
MD = "http://iec.ch/TC57/61970-552/ModelDescription/1#"
RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"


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
        header = root.find("{" + DM + "}DifferenceModel")
        if header is None:
            raise ValueError("No dm:DifferenceModel element")

        supersedes = header.find("{" + MD + "}Model.Supersedes")
        preconditions = _statements(header, "preconditions", base_uri)
        forward = _statements(header, "forwardDifferences", base_uri)
        reverse = _statements(header, "reverseDifferences", base_uri)

        self.id = header.get("{" + RDF_NS + "}about")
        self.created = header.findtext("{" + MD + "}Model.created")
        self.description = header.findtext("{" + MD + "}Model.description")
        self.supersedes = None
        if supersedes is not None:
            self.supersedes = supersedes.get("{" + RDF_NS + "}resource")
        self.preconditions = preconditions
        self.forward = forward
        self.reverse = reverse

    def check_header(self) -> list[str]:
        errors: list[str] = []
        if self.id is None:
            errors.append("Header has no rdf:about")
        if self.created is None:
            errors.append("Header has no md:Model.created")
        if self.supersedes is None:
            errors.append("Header has no md:Model.Supersedes")
        return errors

    def check_forward(self, graph: Graph, version: str | None) -> list[str]:
        errors = self.check_header()
        if errors:
            return errors
        if self.supersedes != version:
            errors.append(f"Header supersedes {self.supersedes}, but the current version is {version}")
        errors.extend(_missing(self.preconditions, graph, "Precondition not met"))
        errors.extend(_missing(self.reverse, graph, "Triple to remove not found"))
        return errors

    def check_reverse(self, graph: Graph, version: str | None) -> list[str]:
        errors = self.check_header()
        if errors:
            return errors
        if self.id != version:
            errors.append(f"{self.id} is not the current version {version}")
        errors.extend(_missing(self.forward, graph, "Triple to remove not found"))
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
    block = header.find("{" + DM + "}" + block_name)
    if block is not None:
        wrapper = ET.Element("{" + RDF_NS + "}RDF")
        wrapper.extend(block)
        graph.parse(data=ET.tostring(wrapper), format="xml", publicID=base_uri)
    return graph


def _missing(statements: Graph, graph: Graph, reason: str) -> list[str]:
    errors: list[str] = []
    for subject, predicate, value in statements:
        if (subject, predicate, value) not in graph:
            errors.append(f"{reason}: {local_name(subject)} {local_name(predicate)} {local_name(value)}")
    return errors
