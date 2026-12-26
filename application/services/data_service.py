from pathlib import Path

from rdflib import Dataset, Graph, URIRef

from application import store
from application.cim_profile.conformance import ProfileMismatch, check_model

# The three serializations accepted on upload.
INPUT_FORMATS = {
    ".xml": "xml", ".rdf": "xml", ".cimxml": "xml",
    ".ttl": "turtle", ".nt": "nt",
}

# The five serializations available for export.
FORMATS: dict[str, tuple[str, str]] = {
    "xml": ("pretty-xml", "application/rdf+xml"),
    "ttl": ("turtle", "text/turtle"),
    "nt": ("nt", "application/n-triples"),
    "trig": ("trig", "application/trig"),
    "nq": ("nquads", "application/n-quads"),
}


def upload_data(file_name: str, content: bytes) -> dict:
    suffix = Path(file_name).suffix.lower()
    rdf_format = INPUT_FORMATS.get(suffix)
    if rdf_format is None:
        raise ValueError("Supported input formats: CIMXML (.xml, .rdf, .cimxml), Turtle (.ttl), N-Triples (.nt)")

    # Parse into a new graph: a bad file must not modify the current network.
    model = Graph()
    model.parse(data=content, format=rdf_format, publicID=store.BASE_URI)
    model.bind("m", store.BASE_URI + "#")

    with store.lock:
        model.bind("cim", store.profile.cim)
        typed_literals = store.profile.apply_datatypes(model)
        errors, warnings = check_model(store.profile, model)
        if errors:
            raise ProfileMismatch(errors)

        # A full upload replaces the previous model and starts a new history.
        store.graph = model
        store.history = []
        store.save_model()
        store.save_history([])
        store.changed()

    return {
        "message": "Model loaded",
        "triples": len(model),
        "typed_literals": typed_literals,
        "warnings": warnings,
    }


def get_data(url_format: str) -> tuple[str, str]:
    url_format = url_format.lower()
    if url_format == "cimxml":
        url_format = "xml"
    if url_format not in FORMATS:
        raise ValueError(f"Unsupported export format: {url_format}")
    rdf_format, content_type = FORMATS[url_format]
    with store.lock:
        return _serialize(rdf_format), content_type


def _serialize(rdf_format: str) -> str:
    # Quad-based serializations need a Dataset, not an ordinary Graph.
    if rdf_format in ("trig", "nquads"):
        dataset = Dataset()
        dataset.bind("cim", store.profile.cim)
        dataset.bind("m", store.BASE_URI + "#")
        network = dataset.graph(URIRef(store.BASE_URI))
        for triple in store.graph:
            network.add(triple)
        return dataset.serialize(format=rdf_format)

    if rdf_format == "pretty-xml":
        return store.graph.serialize(format=rdf_format, base=store.BASE_URI)

    return store.graph.serialize(format=rdf_format)
