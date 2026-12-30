from rdflib import RDF, RDFS, OWL, Namespace
from rdflib.namespace import XSD
from rdflib.plugins.sparql import prepareQuery
from rdflib.plugins.sparql.parserutils import CompValue
from rdflib.query import Result

from application import store
from application.difference_model import MD, DM


def _validate_local_query(node) -> None:
    # SERVICE and dataset clauses can access remote RDF documents/endpoints.
    # This API searches only the uploaded local graph.
    if isinstance(node, CompValue):
        if node.name == "ServiceGraphPattern":
            raise ValueError("SERVICE queries are not supported")
        if node.name == "DatasetClause" or ("datasetClause" in node and node["datasetClause"]):
            raise ValueError("FROM and FROM NAMED are not supported")
        for child in node.values():
            _validate_local_query(child)
    elif isinstance(node, (list, tuple, set)):
        for child in node:
            _validate_local_query(child)


def query_graph(query: str, page_limit: int, page_offset: int) -> bytes:
    if not query.strip():
        raise ValueError("Query must not be empty")
    if not 1 <= page_limit <= 1000 or page_offset < 0:
        raise ValueError("Invalid pagination")

    with store.lock:
        prefixes = dict(store.graph.namespaces())
        prefixes.update({
            "cim": store.profile.cim,
            "m": Namespace(store.BASE_URI + "#"),
            "rdf": RDF,
            "rdfs": RDFS,
            "owl": OWL,
            "xsd": XSD,
            "md": Namespace(MD),
            "dm": Namespace(DM),
        })
        prepared = prepareQuery(query, initNs=prefixes)
        if prepared.algebra.name not in ("SelectQuery", "AskQuery"):
            raise ValueError("Only SELECT and ASK queries are supported")
        _validate_local_query(prepared.algebra)
        result = store.graph.query(prepared)

        if result.type == "SELECT":
            # Keep the query's own LIMIT/OFFSET, then apply the API page.
            # Result.serialize preserves URI/literal types and unbound values.
            page = Result("SELECT")
            page.vars = result.vars
            page.bindings = result.bindings[page_offset:page_offset + page_limit]
            result = page

        return result.serialize(format="json")
