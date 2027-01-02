from application import store
from application.shacl_validator.shacl_validator import load_shapes, validate_graph


def validate(content: bytes) -> dict:
    shapes = load_shapes(content)
    with store.lock:
        conforms, report = validate_graph(store.graph, shapes)
    return {"conforms": conforms, "report": report}


def upload_shapes(content: bytes) -> dict:
    candidate = load_shapes(content)
    with store.lock:
        # Validate the SHACL schema itself before writing it to disk. A valid
        # set of shapes may correctly report violations in the current data.
        conforms, report = validate_graph(store.graph, candidate)
        previous = store.shapes
        try:
            store.shapes = candidate
            store.save_shapes()
        except Exception:
            store.shapes = previous
            raise
        store.shacl_valid = conforms
    return {
        "message": "SHACL shapes loaded",
        "triples": len(candidate),
        "conforms": conforms,
        "report": report,
    }
