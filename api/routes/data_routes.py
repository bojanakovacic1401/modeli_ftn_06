from apiflask import APIBlueprint, abort

from api.contracts import FileUploadRequest
from application.cim_profile.conformance import ProfileMismatch
from application.services import data_service

data_bp = APIBlueprint("data", __name__, url_prefix="/data")


@data_bp.post("")
@data_bp.input(FileUploadRequest, location="files")
def upload_data(files_data):
    file = files_data["file"]
    try:
        return data_service.upload_data(file.filename, file.read())
    except ProfileMismatch as error:
        abort(400, str(error), detail={"errors": error.errors})
    except Exception as error:
        abort(400, f"Invalid model file: {error}")


@data_bp.get("/<url_format>")
def get_data(url_format: str):
    try:
        text, content_type = data_service.get_data(url_format)
    except ValueError as error:
        abort(400, str(error))
    return text, 200, {"Content-Type": content_type}
