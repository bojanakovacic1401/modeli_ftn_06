import sys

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
    return app


if __name__ == "__main__":
    frozen = getattr(sys, "frozen", False)
    create_app().run(debug=not frozen)
