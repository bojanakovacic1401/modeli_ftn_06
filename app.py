from pathlib import Path
from flask import render_template
from application import store
from application.services import data_service, profile_service, validation_service, dashboard_service

from apiflask import APIFlask

from api.routes.data_routes import data_bp
from api.routes.difference_routes import difference_bp
from api.routes.health_routes import health_bp
from api.routes.history_routes import history_bp
from api.routes.profile_routes import profile_bp
from api.routes.report_routes import report_bp
from api.routes.resource_routes import resource_bp
from api.routes.sparql_routes import sparql_bp
from api.routes.validation_routes import validation_bp


def create_app() -> APIFlask:
    app = APIFlask(__name__, title="MPPM API", version="1.0", docs_ui="swagger-ui")
    app.register_blueprint(health_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(data_bp)
    app.register_blueprint(difference_bp)
    app.register_blueprint(resource_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(validation_bp)
    app.register_blueprint(sparql_bp)
    app.register_blueprint(report_bp)
    @app.get("/")
    def dashboard():
        return render_template("dashboard.html")

    @app.get("/ui/state")
    def dashboard_state():
        return dashboard_service.state()

    @app.post("/ui/demo")
    def load_demo():
        fixtures = Path(__file__).resolve().parent / "fixtures"
        with store.lock:
            profile_service.upload_profile((fixtures / "FTN_6.rdf").read_bytes())
            data_service.upload_data("FTN_6-model.xml", (fixtures / "FTN_6-model.xml").read_bytes())
            validation_service.upload_shapes((fixtures / "FTN_6-shapes.ttl").read_bytes())
        return dashboard_service.state()

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", debug=False)
