from apiflask import APIBlueprint

from api.contracts import PageRequest
from application.services import difference_service

history_bp = APIBlueprint("history", __name__, url_prefix="/history")


@history_bp.get("")
@history_bp.input(PageRequest, location="query")
def get_history(query_data):
    entries, total = difference_service.get_history(query_data["limit"], query_data["offset"])
    return entries, 200, {"X-Total-Count": str(total)}
