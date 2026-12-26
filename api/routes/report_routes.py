from apiflask import APIBlueprint, abort

from api.contracts import PageRequest
from application.services import report_service

report_bp = APIBlueprint("reports", __name__, url_prefix="/reports")


@report_bp.get("")
def get_report_names():
    return sorted(report_service.REPORTS)


@report_bp.get("/<name>")
@report_bp.input(PageRequest, location="query")
def get_report(name: str, query_data):
    report = report_service.get_report(name, query_data["limit"], query_data["offset"])
    if report is None:
        abort(404, f"Report {name} not found")
    items, total = report
    return items, 200, {"X-Total-Count": str(total)}
