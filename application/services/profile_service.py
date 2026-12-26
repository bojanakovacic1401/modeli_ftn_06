import io

from application import store
from application.snippet_generator import generate_cimxml


def upload_profile(content: bytes) -> dict:
    with store.lock:
        store.profile.load([io.BytesIO(content)])
        typed_literals = store.profile.apply_datatypes(store.graph)
        store.save_profile()
        store.changed()
        classes = len(store.profile.classes())
        concrete_classes = len(store.profile.concrete_classes())
    return {
        "message": "Profile loaded",
        "classes": classes,
        "concrete_classes": concrete_classes,
        "typed_literals": typed_literals,
    }


def get_profile_as_xml() -> str:
    with store.lock:
        return store.profile.graph.serialize(format="xml")


def get_snippets(use_types: bool) -> str:
    with store.lock:
        return generate_cimxml(store.profile, use_types)
