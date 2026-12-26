from apiflask import APIBlueprint

health_bp = APIBlueprint("health", __name__)


@health_bp.get("/health")
def health():
    return {"status": "ok"}
