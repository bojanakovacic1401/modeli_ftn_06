from apiflask import APIBlueprint, abort

from api.contracts import FileUploadRequest
from application.services import validation_service

validation_bp = APIBlueprint("validation", __name__, url_prefix="/validation")


@validation_bp.post("")
@validation_bp.input(FileUploadRequest, location="files")
def validate(files_data):
    try:
        return validation_service.validate(files_data["file"].read())
    except Exception as error:
        abort(400, f"Invalid SHACL shapes: {error}")


@validation_bp.post("/shapes")
@validation_bp.input(FileUploadRequest, location="files")
def upload_shapes(files_data):
    try:
        return validation_service.upload_shapes(files_data["file"].read())
    except Exception as error:
        abort(400, f"Invalid SHACL shapes: {error}")
