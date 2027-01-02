import json
import sys
import threading
from uuid import uuid4
from pathlib import Path

from rdflib import RDF, Graph, Namespace

from application import reports_cache
from application.cim_profile.cim_profile import CIMProfile
from application.difference_model import MD, DifferenceModel

BASE_URI = "http://example.org/model"

if getattr(sys, "frozen", False):
    STORAGE = Path(sys.executable).parent / "storage"
else:
    STORAGE = Path(__file__).parent.parent / "storage"
MODEL_FILE = STORAGE / "model.nt"
PROFILE_FILE = STORAGE / "profile.rdf"
HISTORY_FILE = STORAGE / "history.json"
SHAPES_FILE = STORAGE / "shapes.ttl"
DIFFERENCES = STORAGE / "differences"

profile = CIMProfile()
graph = Graph()
history: list[dict] = []
shapes = Graph()
shacl_valid = False  # Only true when current graph and saved shapes were validated together.
lock = threading.RLock()


def changed() -> None:
    global shacl_valid
    with lock:
        reports_cache.clear()
        shacl_valid = False


def version() -> str | None:
    if history:
        return history[-1]["id"]
    full_model = graph.value(predicate=RDF.type, object=Namespace(MD).FullModel)
    if full_model is None:
        return None
    return str(full_model)


def save_model() -> None:
    STORAGE.mkdir(exist_ok=True)
    temp_file = MODEL_FILE.with_suffix(".tmp")
    graph.serialize(temp_file, format="nt", encoding="utf-8")
    temp_file.replace(MODEL_FILE)


def save_profile() -> None:
    STORAGE.mkdir(exist_ok=True)
    profile.graph.serialize(PROFILE_FILE, format="xml", encoding="utf-8")


def save_shapes() -> None:
    STORAGE.mkdir(exist_ok=True)
    temp_file = SHAPES_FILE.with_suffix(".tmp")
    shapes.serialize(temp_file, format="turtle", encoding="utf-8")
    temp_file.replace(SHAPES_FILE)


def save_history(new_history: list[dict]) -> None:
    STORAGE.mkdir(exist_ok=True)
    temp_file = HISTORY_FILE.with_suffix(".tmp")
    temp_file.write_text(json.dumps(new_history, indent=2), encoding="utf-8")
    temp_file.replace(HISTORY_FILE)


def save_difference(content: bytes) -> str:
    DIFFERENCES.mkdir(parents=True, exist_ok=True)
    path = DIFFERENCES / f"{uuid4().hex}.xml"
    temp_file = path.with_suffix(".tmp")
    temp_file.write_bytes(content)
    temp_file.replace(path)
    return path.relative_to(STORAGE).as_posix()


def load_difference(file) -> DifferenceModel:
    model = DifferenceModel()
    model.load(file, BASE_URI)
    for statements in [model.preconditions, model.forward, model.reverse]:
        profile.apply_datatypes(statements)
    return model


def restore() -> None:
    global graph, history, shapes
    graph = Graph()
    history = []
    shapes = Graph()
    if SHAPES_FILE.exists():
        shapes = Graph().parse(SHAPES_FILE, format="turtle")
    if MODEL_FILE.exists():
        graph = Graph().parse(MODEL_FILE, format="nt")
        graph.bind("m", BASE_URI + "#")
    if PROFILE_FILE.exists():
        profile.load([str(PROFILE_FILE)])
        profile.apply_datatypes(graph)
    if HISTORY_FILE.exists():
        saved_history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        for entry in saved_history:
            model = load_difference(STORAGE / entry["file"])
            if model.id != entry["id"] or model.supersedes != entry["supersedes"]:
                raise ValueError("Saved history does not match its difference file")
            errors = model.check_forward(graph, version())
            if errors:
                raise ValueError("Saved history cannot be replayed: " + "; ".join(errors))
            model.apply_forward(graph)
            history.append(entry)
    changed()


restore()
