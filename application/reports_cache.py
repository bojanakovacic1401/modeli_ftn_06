# (model version, report name) -> result of the report
_entries: dict[tuple[str | None, str], object] = {}


def get(version: str, report: str):
    #TO DO
    return _entries.get((version, report))  


def put(version: str, report: str, result) -> None:
    #TO DO
    _entries[(version, report)] = result


def clear() -> None:
    #TO DO
    _entries.clear()
