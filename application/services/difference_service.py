import io
from datetime import datetime, timezone

from application import store
from application.difference_model import DifferenceModel
from application.shacl_validator.shacl_validator import validate_change


def _read(content: bytes) -> DifferenceModel:
    try:
        return store.load_difference(io.BytesIO(content))
    except Exception as error:
        raise ValueError(f"Invalid difference model: {error}")


def check_difference_model(content: bytes) -> dict:
    raise NotImplementedError


def apply_forward(content: bytes) -> tuple[list[str], str | None]:
    # TODO
    # model, content = _read(file)
    # ...
    # errors = model.check_forward(store.graph, store.version())
    # ...
    raise NotImplementedError


def apply_reverse() -> tuple[list[str], str | None]:
    # TODO
    # ...
    # model = store.last_difference()
    # ...
    raise NotImplementedError


def get_history(limit: int, offset: int) -> tuple[list[dict], int]:
    return store.history[offset:offset + limit], len(store.history)
