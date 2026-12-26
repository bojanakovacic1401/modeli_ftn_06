import io

from apiflask import APIBlueprint, abort

from api.contracts import FileUploadRequest
from application import store
from application.cim_profile.conformance import check_difference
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
    content = files_data["file"].read()
    try:
        with store.lock:
            # the model must stay readable with the loaded profile, otherwise nothing is applied
            errors = _profile_errors(content)
            if not errors:
                errors, version = difference_service.apply_forward(content)
    except ValueError as error:
        abort(400, str(error))
    if errors:
        abort(409, "Forward differences cannot be applied", detail={"errors": errors})
    return {"message": "Forward differences applied", "version": version}, 201


def _profile_errors(content: bytes) -> list[str]:
    """A file that is not a difference model is not checked here: applying it reports the error."""
    try:
        model = store.load_difference(io.BytesIO(content))
    except Exception:
        return []
    return check_difference(store.profile, store.graph, model)


@difference_bp.post("/reverse")
def apply_reverse_differences():
    errors, version = difference_service.apply_reverse()
    if errors:
        abort(409, "Reverse differences cannot be applied", detail={"errors": errors})
    return {"message": "Reverse differences applied", "version": version}, 201
