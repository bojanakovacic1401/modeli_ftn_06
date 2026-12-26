from apiflask import APIBlueprint, abort

from api.contracts import PageRequest, SparqlRequest
from application.services import sparql_service

sparql_bp = APIBlueprint("sparql", __name__, url_prefix="/sparql")


@sparql_bp.post("")
@sparql_bp.input(SparqlRequest)
@sparql_bp.input(PageRequest, location="query")
def select(json_data, query_data):
    try:
        result = sparql_service.query_graph(json_data["query"], query_data["limit"], query_data["offset"])
    except Exception as error:
        abort(400, f"Invalid SPARQL query: {error}")
    return result, 200, {"Content-Type": "application/sparql-results+json"}
