from copy import deepcopy

# (model version, report name) -> full, ordered report.
# All accesses are inside store.lock. Cache the complete result, not a page.
_entries: dict[tuple[str | None, str], list[dict]] = {}


def get(version: str | None, report: str) -> list[dict] | None:
    result = _entries.get((version, report))
    return deepcopy(result) if result is not None else None


def put(version: str | None, report: str, result: list[dict]) -> None:
    _entries[(version, report)] = deepcopy(result)


def clear() -> None:
    _entries.clear()
