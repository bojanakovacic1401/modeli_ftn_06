import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import Graph, Namespace, RDF, URIRef

from app import create_app
from application import store
from application.cim_profile.cim_profile import CIMProfile

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CIM = Namespace("http://iec.ch/TC57/CIM100#")
M = Namespace(store.BASE_URI + "#")


class PhaseTwoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        directory = Path(self.tmp.name)
        self.state = patch.multiple(
            store,
            STORAGE=directory,
            MODEL_FILE=directory / "model.nt",
            PROFILE_FILE=directory / "profile.rdf",
            HISTORY_FILE=directory / "history.json",
            SHAPES_FILE=directory / "shapes.ttl",
            DIFFERENCES=directory / "differences",
            graph=Graph(),
            profile=CIMProfile(),
            history=[],
            shapes=Graph(),
        )
        self.state.start()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.state.stop)
        self.client = create_app().test_client()
        for route, filename in (("/profiles", "FTN_6.rdf"), ("/data", "FTN_6-model.xml")):
            response = self.client.post(
                route,
                data={"file": (io.BytesIO((FIXTURES / filename).read_bytes()), filename)},
                content_type="multipart/form-data",
            )
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))

    def get_json(self, path, query_string=None):
        response = self.client.get(path, query_string=query_string)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response.json

    def sparql(self, query, **pagination):
        return self.client.post("/sparql", json={"query": query}, query_string=pagination)

    def test_get_values_attributes_enums_and_inverse_associations(self):
        transformer = self.get_json("/resources/PT_1")
        self.assertEqual(transformer["uid"], "PT_1")
        self.assertEqual(transformer["type"], "PowerTransformer")
        self.assertEqual(transformer["attributes"]["IdentifiedObject.name"], "Transformator 1")
        self.assertEqual(transformer["associations"]["ConductingEquipment.Terminals"], ["T_1_1", "T_1_2"])
        self.assertEqual(transformer["associations"]["PowerTransformer.PowerTransformerEnd"], ["PTE_1_1", "PTE_1_2"])
        terminal = self.get_json("/resources/T_1_1")
        self.assertEqual(terminal["enumerations"]["Terminal.phases"], "PhaseCode.ABC")
        self.assertEqual(terminal["associations"]["Terminal.ConductingEquipment"], "PT_1")
        self.assertTrue(terminal["attributes"]["ACDCTerminal.connected"])

    def test_get_extent_values_same_type_and_class(self):
        result = self.get_json("/resources/PT_1/extent")
        self.assertEqual([r["uid"] for r in result], ["PT_1", "PT_2", "PT_3", "PT_4"])
        by_type = self.get_json("/resources/PowerTransformer/extent")
        self.assertEqual(result, by_type)
        inherited = self.get_json("/resources/ConductingEquipment/extent")
        self.assertEqual(result, inherited)
        self.assertEqual(len(self.get_json("/resources/Terminal/extent")), 8)

    def test_get_related_values_both_directions(self):
        result = self.get_json("/resources/PT_1/related")
        self.assertEqual({r["uid"] for r in result}, {"PTE_1_1", "PTE_1_2", "T_1_1", "T_1_2"})
        for node in result:
            self.assertNotEqual(node["uid"], "PT_1")
        # Adding both role triples must not duplicate a related resource.
        store.graph.add((M.PT_1, CIM["ConductingEquipment.Terminals"], M.T_1_1))
        self.assertEqual(self.get_json("/resources/PT_1/related"), result)

    def test_descendent_path_and_selected_properties(self):
        result = self.get_json("/resources/descendent-values", [
            ("sources", "PT_1"),
            ("path", "ConductingEquipment.Terminals"),
            ("path", "Terminal.ConnectivityNode"),
            ("properties", "IdentifiedObject.name"),
        ])
        self.assertEqual([r["uid"] for r in result], ["CN_1", "CN_2"])
        for resource in result:
            self.assertEqual(list(resource["attributes"]), ["IdentifiedObject.name"])
            self.assertEqual(resource["associations"], {})
            self.assertEqual(resource["enumerations"], {})

    def test_descendent_tail_terminates_cycles_and_deduplicates(self):
        result = self.get_json("/resources/descendent-values", [
            ("sources", "PT_1"), ("sources", "PT_1"),
            ("tail", "ConductingEquipment.Terminals"),
            ("tail", "Terminal.ConnectivityNode"),
        ])
        self.assertEqual({r["uid"] for r in result},
                         {"PT_1", "PT_2", "CN_1", "CN_2", "T_1_1", "T_1_2", "T_2_1", "T_2_2"})
        self.assertEqual(len(result), 8)
        result = self.get_json("/resources/descendent-values", [
            ("sources", "T_1_1"), ("path", "Terminal.phases"),
        ])
        self.assertEqual(result, [])

    def test_unknown_resources_and_empty_matches(self):
        for path in ("/resources/unknown", "/resources/unknown/extent",
                     "/resources/unknown/related", "/resources/FTN6_v1"):
            self.assertEqual(self.client.get(path).status_code, 404)
        result = self.get_json("/resources/descendent-values", [("sources", "unknown")])
        self.assertEqual(result, [])

    def test_sparql_select_pagination_and_typed_results(self):
        query = """
            SELECT ?id ?connected WHERE {
                ?id a cim:Terminal ;
                    cim:ACDCTerminal.connected ?connected .
            } ORDER BY ?id
        """
        response = self.sparql(query, limit=2, offset=2)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertIn("application/sparql-results+json", response.content_type)
        # Flask recognises +json.
        rows = response.json["results"]["bindings"]
        self.assertEqual([row["id"]["value"] for row in rows],
                         [str(M.T_2_1), str(M.T_2_2)])
        self.assertEqual(rows[0]["connected"]["datatype"], "http://www.w3.org/2001/XMLSchema#boolean")
        self.assertEqual(self.sparql(query, offset=100).json["results"]["bindings"], [])

    def test_sparql_query_limit_group_by_ask_and_optional(self):
        query = """
            SELECT ?type (COUNT(?id) AS ?count) WHERE {
                ?id a ?type .
                FILTER(STRSTARTS(STR(?type), STR(cim:)))
            } GROUP BY ?type ORDER BY ?type
        """
        response = self.sparql(query)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        rows = response.json["results"]["bindings"]
        counts = {row["type"]["value"].split("#")[-1]: int(row["count"]["value"]) for row in rows}
        self.assertEqual(counts, {"ConnectivityNode": 4, "PowerTransformer": 4,
                                  "PowerTransformerEnd": 8, "RatioTapChanger": 4, "Terminal": 8})
        response = self.sparql("ASK { m:PT_1 a cim:PowerTransformer }")
        self.assertTrue(response.json["boolean"])
        response = self.sparql("ASK { m:missing a cim:PowerTransformer }")
        self.assertFalse(response.json["boolean"])
        response = self.sparql("""
            SELECT ?id ?missing WHERE {
                ?id a cim:Terminal .
                OPTIONAL { ?id cim:FakeProperty ?missing }
            } ORDER BY ?id LIMIT 3 OFFSET 1
        """, limit=1, offset=1)
        rows = response.json["results"]["bindings"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"]["value"], str(M.T_2_1))
        self.assertNotIn("missing", rows[0])

    def test_sparql_rejects_updates_malformed_and_external_queries(self):
        old = set(store.graph)
        for query in (
            "",
            "NOT SPARQL",
            "DELETE WHERE { ?s ?p ?o }",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
            "SELECT * WHERE { SERVICE <http://127.0.0.1:1/> { ?s ?p ?o } }",
            "SELECT * FROM <http://127.0.0.1:1/> WHERE { ?s ?p ?o }",
            "SELECT * FROM NAMED <http://127.0.0.1:1/> WHERE { GRAPH ?g { ?s ?p ?o } }",
        ):
            with self.subTest(query=query):
                response = self.sparql(query)
                self.assertEqual(response.status_code, 400, response.get_data(as_text=True))
        self.assertEqual(self.sparql("SELECT * WHERE {?s ?p ?o}", limit=0).status_code, 422)
        self.assertEqual(set(store.graph), old)


if __name__ == "__main__":
    unittest.main()
