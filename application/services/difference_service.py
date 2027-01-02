"""Transactional difference validation, application and rollback."""
import io
from copy import deepcopy
from datetime import datetime, timezone

from rdflib import Graph, RDF, URIRef
from application import store
from application.cim_profile.conformance import check_model, changed_subjects, META_NAMESPACES
from application.difference_model import DifferenceModel, MD, DM
from application.shacl_validator.shacl_validator import validate_change


def _read(content: bytes) -> DifferenceModel:
    try:
        return store.load_difference(io.BytesIO(content))
    except Exception as error:
        raise ValueError(f"Invalid difference model: {error}") from error


def _candidate() -> Graph:
    copy = Graph()
    for prefix, namespace in store.graph.namespaces():
        copy.bind(prefix, namespace)
    copy += store.graph
    return copy


def _validate_candidate(before: Graph, after: Graph, model: DifferenceModel) -> tuple[list[str], list[str], str | None]:
    # Include objects that were referenced before the update (deletion can
    # affect the surviving inverse side). Check all known typed resources too.
    subjects = (changed_subjects(before, model.forward, model.reverse)
                | changed_subjects(after, model.forward, model.reverse)
                | set(after.subjects(RDF.type, None)))
    errors, warnings = check_model(store.profile, after, subjects)
    report = None
    if not errors and len(store.shapes):
        conforms, report = validate_change(after, store.shapes, [model.forward, model.reverse],
                                           before=before, previous_valid=store.shacl_valid)
        if not conforms:
            errors.append("SHACL validation failed: " + report)
    return errors, warnings, report


def _plan(model: DifferenceModel):
    errors = model.check_forward(store.graph, store.version())
    used = {entry["id"] for entry in store.history}
    used.update(str(subject) for subject in store.graph.subjects(RDF.type, URIRef(MD + "FullModel")))
    if model.id in used:
        errors.append("Difference ID is already part of this version chain")
    if not store.profile.classes():
        errors.append("Load a CIM profile before applying differences")
    # Model IDs belong to the version chain; modifying FullModel metadata as
    # ordinary data would make restart and rollback inconsistent.
    metadata = set(store.graph.subjects(RDF.type, URIRef(MD + "FullModel")))
    for s, p, o in set(model.forward) | set(model.reverse):
        if s in metadata or str(p).startswith((MD, DM)) or (
            p == RDF.type and str(o).startswith(META_NAMESPACES)
        ):
            errors.append("Difference cannot change FullModel or DifferenceModel metadata")
            break
    if errors:
        return None, errors, [], None
    after = _candidate()
    model.apply_forward(after)
    errors, warnings, report = _validate_candidate(store.graph, after, model)
    return after, errors, warnings, report


def check_difference_model(content: bytes) -> dict:
    with store.lock:
        model = _read(content)
        _, errors, warnings, report = _plan(model)
        return {
            "valid": not errors,
            "id": model.id,
            "supersedes": model.supersedes,
            "current_version": store.version(),
            "preconditions": len(model.preconditions),
            "forward": len(model.forward),
            "reverse": len(model.reverse),
            "shacl_checked": report is not None,
            "shacl_report": report,
            "errors": errors,
            "warnings": warnings,
        }


def apply_forward(content: bytes) -> tuple[list[str], str | None]:
    with store.lock:
        model = _read(content)
        after, errors, _, _ = _plan(model)
        if errors:
            return errors, store.version()
        # Difference files are immutable; the atomic history replacement is
        # the commit point. The base snapshot remains untouched.
        file = store.save_difference(content)
        entry = {
            "id": model.id,
            "supersedes": model.supersedes,
            "created": model.created,
            "description": model.description,
            "applied_at": datetime.now(timezone.utc).isoformat(),
            "file": file,
            "forward": len(model.forward),
            "reverse": len(model.reverse),
        }
        new_history = [*store.history, entry]
        store.save_history(new_history)
        store.graph = after
        store.history = new_history
        store.changed()
        store.shacl_valid = bool(len(store.shapes))
        return [], store.version()


def apply_reverse() -> tuple[list[str], str | None]:
    with store.lock:
        if not store.history:
            return ["No applied difference to reverse"], store.version()
        entry = store.history[-1]
        model = store.load_difference(store.STORAGE / entry["file"])
        errors = model.check_reverse(store.graph, store.version())
        if errors:
            return errors, store.version()
        after = _candidate()
        model.apply_reverse(after)
        errors, _, _ = _validate_candidate(store.graph, after, model)
        if errors:
            return errors, store.version()
        new_history = store.history[:-1]
        store.save_history(new_history)
        store.graph = after
        store.history = new_history
        store.changed()
        store.shacl_valid = bool(len(store.shapes))
        return [], store.version()


def get_history(limit: int, offset: int) -> tuple[list[dict], int]:
    with store.lock:
        return deepcopy(store.history[offset:offset + limit]), len(store.history)
