from apiflask import APIBlueprint, abort

from api.contracts import FileUploadRequest
from application.services import difference_service

difference_bp = APIBlueprint("differences", __name__, url_prefix="/differences")


@difference_bp.post("")
@difference_bp.input(FileUploadRequest, location="files")
def check_difference_model(files_data):
    try:
        return difference_service.check_difference_model(files_data["file"].read())
    except ValueError as error:
        abort(400, str(error))


@difference_bp.post("/forward")
@difference_bp.input(FileUploadRequest, location="files")
def apply_forward_differences(files_data):
    try:
        errors, version = difference_service.apply_forward(files_data["file"].read())
    except ValueError as error:
        abort(400, str(error))
    if errors:
        abort(409, "Forward differences cannot be applied", detail={"errors": errors})
    return {"message": "Forward differences applied", "version": version}, 201


@difference_bp.post("/reverse")
def apply_reverse_differences():
    errors, version = difference_service.apply_reverse()
    if errors:
        abort(409, "Reverse differences cannot be applied", detail={"errors": errors})
    return {"message": "Reverse differences applied", "version": version}, 201
