from apiflask import APIBlueprint, abort

from api.contracts import FileUploadRequest, SnippetsRequest
from application.services import profile_service

profile_bp = APIBlueprint("profiles", __name__, url_prefix="/profiles")


@profile_bp.post("")
@profile_bp.input(FileUploadRequest, location="files")
def upload_profile(files_data):
    try:
        return profile_service.upload_profile(files_data["file"].read())
    except Exception as error:
        abort(400, f"Invalid RDFS profile: {error}")


@profile_bp.get("")
def get_profile():
    return profile_service.get_profile_as_xml(), 200, {"Content-Type": "application/rdf+xml"}


@profile_bp.get("/snippets")
@profile_bp.input(SnippetsRequest, location="query")
def get_snippets(query_data):
    return profile_service.get_snippets(query_data["use_types"]), 200, {"Content-Type": "application/rdf+xml"}
