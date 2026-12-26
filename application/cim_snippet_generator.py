import argparse
from pathlib import Path

from rdflib import RDF, RDFS
from rdflib.term import Node

from application.cim_profile.cim_profile import CIMS, CIMProfile, local_name

RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
XML_BASE = "http://example.org/model"


def qname(profile: CIMProfile, node: Node) -> str:
    return profile.graph.namespace_manager.qname(node)


def output_namespaces(profile: CIMProfile) -> dict[str, str]:
    namespaces = {"rdf": RDF_NS}
    terms = list(profile.graph.subjects(RDF.type, RDFS.Class)) + list(profile.graph.subjects(RDFS.domain, None))
    for term in terms:
        prefix, namespace, _ = profile.graph.namespace_manager.compute_qname(term)
        namespaces[prefix] = str(namespace)
    return namespaces


def inverse_of(profile: CIMProfile, prop: Node) -> Node | None:
    return profile.graph.value(prop, CIMS.inverseRoleName)


def is_serialized(profile: CIMProfile, prop: Node) -> bool:
    if profile.property_kind(prop) != "association":
        return True

    if not profile.is_many(prop):
        return True

    inverse = inverse_of(profile, prop)
    if inverse is None:
        return False
    if not profile.is_many(inverse):
        return False

    if profile.multiplicity(prop) == "1..n":
        return True
    return False


def write_property(profile: CIMProfile, prop: Node, use_types: bool = True) -> str:
    tag = qname(profile, prop)

    match profile.property_kind(prop):
        case "association":
            return f'<{tag} rdf:resource="#"/>'
        case "enumeration":
            enumeration = profile.graph.value(prop, RDFS.range)
            return f'<{tag} rdf:resource="{enumeration}."/>'
        case "datatype" | "primitive":
            data_type = profile.graph.value(prop, CIMS.dataType)
            xsd_type = profile.xsd_type(data_type)
            if not use_types or xsd_type is None:
                return f"<{tag}></{tag}>"
            return f'<{tag} rdf:datatype="{xsd_type}"></{tag}>'
        case _:
            raise ValueError(f"{local_name(prop)}: invalid property")


def write_snippet(profile: CIMProfile, cim_class: Node, instance_id: str | None = None, use_types: bool = True) -> str:
    if not profile.is_concrete(cim_class):
        raise ValueError(f"{local_name(cim_class)} is not a concrete class and cannot be instantiated")

    class_name = local_name(cim_class)
    instance_id = instance_id or f"{class_name}_1"

    tag = qname(profile, cim_class)
    lines = [f'<{tag} rdf:ID="{instance_id}">']
    for prop in profile.all_properties(cim_class):
        if is_serialized(profile, prop):
            lines.append(f"    {write_property(profile, prop, use_types)}")
    lines.append(f"</{tag}>")
    return "\n".join(lines)


def generate_cimxml(profile: CIMProfile, use_types: bool = True) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<rdf:RDF"]
    for prefix, uri in output_namespaces(profile).items():
        lines.append(f'    xmlns:{prefix}="{uri}"')
    lines.append(f'    xml:base="{XML_BASE}">')

    for cim_class in profile.concrete_classes():
        lines.append("")
        lines.append(write_snippet(profile, cim_class, use_types=use_types))

    lines.append("")
    lines.append("</rdf:RDF>")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", nargs="?", default="Transformer-rdfs.xml")
    parser.add_argument("-o", "--output")
    args = parser.parse_args()

    profile_path = Path(args.profile)
    output_path = profile_path.with_name(profile_path.stem + "-snippets.xml")
    if args.output:
        output_path = Path(args.output)

    profile = CIMProfile(str(profile_path))
    output_path.write_text(generate_cimxml(profile), encoding="utf-8")
    print(f"Written: {output_path}")


if __name__ == "__main__":
    main()
