"""Checks that a CIM model can be read with a profile, the way a converter generated from the profile reads it."""
from collections import Counter

from rdflib import OWL, RDF, RDFS, Graph, Literal, URIRef
from rdflib.term import Node
from rdflib.util import guess_format

from application.cim_profile.cim_profile import CIMS, CIMProfile, local_name

# types in these namespaces describe the file, not the model, e.g. md:FullModel
META_NAMESPACES = (
    str(RDF), str(RDFS), str(OWL),
    "http://iec.ch/TC57/61970-552/ModelDescription/1#",
    "http://iec.ch/TC57/61970-552/DifferenceModel/1#",
)
# more messages than this are counted, not listed
MAX_MESSAGES = 100


class ProfileMismatch(ValueError):
    """The model cannot be read with the profile."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("The model does not match the profile")
        self.errors = errors


def namespace(uri) -> str:
    return str(uri).rpartition("#")[0] + "#"


def bounds(multiplicity: str) -> tuple[int, int | None]:
    """'0..1' -> (0, 1), '1..n' -> (1, None), '1' -> (1, 1). None means no upper bound."""
    low, _, high = multiplicity.partition("..")
    high = high or low
    lower = 0 if low in ("n", "*") else int(low)
    upper = None if high in ("n", "*") else int(high)
    return lower, upper


class Conformance:
    def __init__(self, profile: CIMProfile, graph: Graph) -> None:
        self.profile = profile
        self.graph = graph
        self.classes = set(profile.classes())
        self.properties = set(profile.graph.subjects(RDF.type, RDF.Property))
        self.namespaces = {namespace(node) for node in self.classes | self.properties}
        self.concrete = set(profile.concrete_classes())
        # problems a converter reads past, e.g. a missing required attribute
        self.warnings: list[str] = []
        # computed once per class
        self._ancestors: dict[Node, set[Node]] = {}
        self._class_properties: dict[Node, list[Node]] = {}

    def ancestors(self, cim_class: Node) -> set[Node]:
        if cim_class not in self._ancestors:
            self._ancestors[cim_class] = set(self.profile.inheritance_chain(cim_class))
        return self._ancestors[cim_class]

    def class_properties(self, cim_class: Node) -> list[Node]:
        if cim_class not in self._class_properties:
            self._class_properties[cim_class] = self.profile.all_properties(cim_class)
        return self._class_properties[cim_class]

    def class_of(self, subject: Node) -> tuple[Node | None, list[str]]:
        """The profile class of subject, or None with the errors if it has none."""
        types = [t for t in self.graph.objects(subject, RDF.type) if not str(t).startswith(META_NAMESPACES)]
        if not types:
            return None, []
        known = [t for t in types if t in self.classes]
        unknown = [t for t in types if t not in self.classes]
        name = local_name(subject)
        if unknown:
            return None, [f"{name}: class {local_name(t)} is not in the profile" for t in unknown]
        if len(known) > 1:
            return None, [f"{name}: more than one class ({', '.join(sorted(local_name(t) for t in known))})"]
        return known[0], []

    def check(self, subjects=None) -> tuple[list[str], list[str]]:
        """Checks the given subjects, or every typed subject of the graph. Returns (errors, warnings)."""
        if subjects is None:
            subjects = set(self.graph.subjects(RDF.type, None))
        errors: list[str] = []
        for subject in sorted(subjects, key=str):
            errors.extend(self.check_subject(subject))
        return _shorten(errors), _shorten(self.warnings)

    def check_subject(self, subject: Node) -> list[str]:
        # a removed object has no triples left
        if (subject, None, None) not in self.graph:
            return []
        cim_class, errors = self.class_of(subject)
        name = local_name(subject)
        if cim_class is None:
            if not errors and self._has_profile_properties(subject):
                errors.append(f"{name}: has no rdf:type")
            return errors

        # a profile without the 'concrete' stereotype is not checked for it
        if self.concrete and cim_class not in self.concrete:
            errors.append(f"{name}: class {local_name(cim_class)} is not concrete")

        allowed = set(self.class_properties(cim_class))
        counts: Counter = Counter()
        for predicate, value in self.graph.predicate_objects(subject):
            if predicate == RDF.type or namespace(predicate) not in self.namespaces:
                # extension properties in other namespaces are skipped, like a converter skips them
                continue
            if predicate not in self.properties:
                errors.append(f"{name}: property {local_name(predicate)} is not in the profile")
                continue
            if predicate not in allowed:
                domain = self.profile.graph.value(predicate, RDFS.domain)
                errors.append(f"{name}: property {local_name(predicate)} belongs to "
                              f"{local_name(domain)}, not to {local_name(cim_class)}")
                continue
            counts[predicate] += 1
            errors.extend(self.check_value(name, predicate, value))

        for prop in allowed:
            count = counts[prop] + self._inverse_count(subject, prop)
            multiplicity = self.profile.multiplicity(prop)
            lower, upper = bounds(multiplicity)
            if count < lower:
                self.warnings.append(f"{name}: {local_name(prop)} is required ({multiplicity})")
            if upper is not None and count > upper:
                errors.append(f"{name}: {local_name(prop)} has {count} values, "
                              f"at most {upper} allowed ({multiplicity})")
        return errors

    def check_value(self, name: str, prop: Node, value: Node) -> list[str]:
        kind = self.profile.property_kind(prop)
        prop_name = local_name(prop)
        if kind in ("primitive", "datatype"):
            if not isinstance(value, Literal):
                return [f"{name}: {prop_name} must be a value, not a reference"]
            if value.ill_typed:
                return [f"{name}: {prop_name} value '{value}' is not a valid {local_name(value.datatype)}"]
            return []

        range_class = self.profile.graph.value(prop, RDFS.range)
        if kind == "enumeration":
            allowed = self.profile.enum_values(range_class)
            # CIMXML writes enum values as references, some files also as text: 'A' or 'PhaseCode.A'
            names = {local_name(v) for v in allowed} | {local_name(v).rpartition(".")[2] for v in allowed}
            if value in allowed or (isinstance(value, Literal) and str(value) in names):
                return []
            return [f"{name}: {prop_name} value '{local_name(value)}' is not in {local_name(range_class)}"]

        if not isinstance(value, URIRef):
            return [f"{name}: {prop_name} must be a reference, not a value"]
        target_class, _ = self.class_of(value)
        if target_class is None:
            return [f"{name}: {prop_name} refers to {local_name(value)}, which is not in the model"]
        if range_class is not None and range_class not in self.ancestors(target_class):
            return [f"{name}: {prop_name} refers to {local_name(value)} of class {local_name(target_class)}, "
                    f"expected {local_name(range_class)}"]
        return []

    def _inverse_count(self, subject: Node, prop: Node) -> int:
        """References written from the other end of an association count for this end too."""
        inverse = self.profile.graph.value(prop, CIMS.inverseRoleName)
        if inverse is None:
            return 0
        # If both ends were written explicitly, they describe the same link.
        direct = set(self.graph.objects(subject, prop))
        reverse = set(self.graph.subjects(inverse, subject))
        return len(reverse - direct)

    def _has_profile_properties(self, subject: Node) -> bool:
        return any(namespace(p) in self.namespaces for p in self.graph.predicates(subject))


def _shorten(messages: list[str]) -> list[str]:
    if len(messages) > MAX_MESSAGES:
        return messages[:MAX_MESSAGES] + [f"... and {len(messages) - MAX_MESSAGES} more"]
    return messages


def check_model(profile: CIMProfile, graph: Graph, subjects=None) -> tuple[list[str], list[str]]:
    """(errors, warnings). Errors make the model unreadable with the profile, like a converter
    generated from the profile would fail on them. Both are empty if no profile is loaded."""
    if not profile.classes():
        return [], []
    return Conformance(profile, graph).check(subjects)


def changed_subjects(graph: Graph, *changes: Graph) -> set[Node]:
    """The subjects of the changed triples, and the objects that refer to them or that they refer to."""
    subjects: set[Node] = set()
    for change in changes:
        for subject, _, value in change:
            subjects.add(subject)
            if isinstance(value, URIRef):
                subjects.add(value)
    referring = {s for target in subjects for s in graph.subjects(None, target)}
    return subjects | referring


def check_data_file(profile: CIMProfile, file_name: str, content: bytes, base_uri: str) -> list[str]:
    """Checks an uploaded model file before it is loaded. Returns the warnings, raises ProfileMismatch.
    A file that cannot be parsed is not checked here: loading it reports the error."""
    rdf_format = guess_format(file_name)
    if rdf_format is None:
        return []
    graph = Graph()
    try:
        graph.parse(data=content, format=rdf_format, publicID=base_uri)
    except Exception:
        return []
    profile.apply_datatypes(graph)
    errors, warnings = check_model(profile, graph)
    if errors:
        raise ProfileMismatch(errors)
    return warnings


def check_difference(profile: CIMProfile, graph: Graph, model) -> list[str]:
    """Errors the model would have after the forward differences of model. graph is not changed."""
    after = Graph()
    after += graph
    model.apply_forward(after)
    errors, _ = check_model(profile, after, changed_subjects(after, model.forward, model.reverse))
    return errors
