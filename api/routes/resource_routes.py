from apiflask import APIBlueprint, abort

from api.contracts import DescendentValuesRequest
from application.services import resource_service

resource_bp = APIBlueprint("resources", __name__, url_prefix="/resources")


@resource_bp.get("/descendent-values")
@resource_bp.input(DescendentValuesRequest, location="query")
def get_descendent_values(query_data):
    return resource_service.get_descendent_values(
        query_data["sources"], query_data["path"], query_data["tail"], query_data["properties"])


@resource_bp.get("/<uid>")
def get_values(uid: str):
    resource = resource_service.get_values(uid)
    if resource is None:
        abort(404, f"Resource {uid} not found")
    return resource


@resource_bp.get("/<uid>/extent")
def get_extent_values(uid: str):
    resources = resource_service.get_extent_values(uid)
    if resources is None:
        abort(404, f"Resource {uid} not found")
    return resources


@resource_bp.get("/<uid>/related")
def get_related_values(uid: str):
    resources = resource_service.get_related_values(uid)
    if resources is None:
        abort(404, f"Resource {uid} not found")
    return resources
