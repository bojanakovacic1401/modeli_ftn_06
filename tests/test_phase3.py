import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import Graph, Literal, Namespace
from rdflib.compare import isomorphic
from rdflib.namespace import XSD

from app import create_app
from application import reports_cache, store
from application.cim_profile.cim_profile import CIMProfile

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CIM = Namespace("http://iec.ch/TC57/CIM100#")
M = Namespace(store.BASE_URI + "#")
SHAPES = (FIXTURES / "FTN_6-shapes.ttl").read_bytes()


class PhaseThreeTests(unittest.TestCase):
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
        reports_cache.clear()
        self.addCleanup(reports_cache.clear)
        self.client = create_app().test_client()
        self.upload("/profiles", "FTN_6.rdf")
        self.upload("/data", "FTN_6-model.xml")

    def post_file(self, path, filename, content):
        return self.client.post(
            path, data={"file": (io.BytesIO(content), filename)},
            content_type="multipart/form-data",
        )

    def upload(self, path, filename, content=None):
        if content is None:
            content = (FIXTURES / filename).read_bytes()
        response = self.post_file(path, filename, content)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response

    def report(self, name, **query):
        response = self.client.get("/reports/" + name, query_string=query)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response

    def test_reports_and_pagination(self):
        self.assertEqual(
            self.client.get("/reports").json,
            ["children-counts", "duplicate-names", "type-counts"],
        )
        expected = [
            {"type": "PowerTransformerEnd", "count": 8},
            {"type": "Terminal", "count": 8},
            {"type": "ConnectivityNode", "count": 4},
            {"type": "PowerTransformer", "count": 4},
            {"type": "RatioTapChanger", "count": 4},
        ]
        response = self.report("type-counts")
        self.assertEqual(response.json, expected)
        self.assertEqual(response.headers["X-Total-Count"], "5")
        response = self.report("type-counts", limit=2, offset=2)
        self.assertEqual(response.json, expected[2:4])
        self.assertEqual(response.headers["X-Total-Count"], "5")
        self.assertEqual(self.report("type-counts", offset=99).json, [])
        self.assertEqual(self.client.get("/reports/unknown").status_code, 404)
        self.assertEqual(self.client.get("/reports/type-counts?limit=0").status_code, 422)

    def test_report_cache_empty_results_pages_and_same_version_reload(self):
        version = store.version()
        self.assertIsNone(reports_cache.get(version, "type-counts"))
        with patch.object(store.graph, "query", wraps=store.graph.query) as query:
            self.report("type-counts", limit=2)
            self.report("type-counts", limit=2, offset=2)
            self.report("duplicate-names")
            self.report("duplicate-names")
            self.assertEqual(query.call_count, 2)
        # Reload a valid file with a duplicate name but the same FullModel ID.
        self.upload("/data", "FTN_6-model-duplicate-names.xml")
        self.assertEqual(store.version(), version)
        self.assertIsNone(reports_cache.get(version, "duplicate-names"))
        self.assertEqual(self.report("duplicate-names").json,
                         [{"name": "Transformator 1", "count": 2, "resources": ["PT_1", "PT_2"]}])
        self.upload("/profiles", "FTN_6.rdf")
        self.assertIsNone(reports_cache.get(version, "duplicate-names"))

    def test_children_counts_and_both_association_directions(self):
        result = self.report("children-counts").json
        self.assertEqual(len(result), 4)
        self.assertEqual(result[0], {"parent": "PT_1", "type": "PowerTransformer",
                                    "name": "Transformator 1", "count": 2,
                                    "children": ["T_1_1", "T_1_2"]})
        store.graph.add((M.PT_1, CIM["ConductingEquipment.Terminals"], M.T_1_1))
        store.graph.remove((M.T_1_2, CIM["Terminal.ConductingEquipment"], M.PT_1))
        store.graph.add((M.PT_1, CIM["ConductingEquipment.Terminals"], M.T_1_2))
        store.changed()
        self.assertEqual(self.report("children-counts").json, result)

    def test_cached_result_cannot_be_mutated(self):
        self.report("children-counts")
        version = store.version()
        cached = reports_cache.get(version, "children-counts")
        cached[0]["children"].append("fake")
        self.assertNotIn("fake", reports_cache.get(version, "children-counts")[0]["children"])

    def test_valid_model_and_temporary_shapes(self):
        original = set(store.graph)
        response = self.upload("/validation", "FTN_6-shapes.ttl")
        self.assertTrue(response.json["conforms"])
        self.assertFalse(store.SHAPES_FILE.exists())
        self.assertEqual(len(store.shapes), 0)
        self.assertEqual(set(store.graph), original)

    def test_invalid_model_reports_two_violations(self):
        self.upload("/data", "FTN_6-model-invalid-shacl.xml")
        response = self.upload("/validation", "FTN_6-shapes.ttl")
        self.assertFalse(response.json["conforms"])
        self.assertIn("PT_1", response.json["report"])
        self.assertIn("PTE_1_1", response.json["report"])
        self.assertIn("MinCountConstraintComponent", response.json["report"])
        self.assertIn("MinExclusiveConstraintComponent", response.json["report"])

    def test_shapes_persistence_and_invalid_upload(self):
        uploaded = self.upload("/validation/shapes", "FTN_6-shapes.ttl")
        self.assertTrue(uploaded.json["conforms"])
        self.assertTrue(store.SHAPES_FILE.exists())
        expected = store.shapes
        expected_bytes = store.SHAPES_FILE.read_bytes()
        self.assertEqual(len(expected), uploaded.json["triples"])
        for invalid in (b"not turtle", b"@prefix x: <http://x/> . x:a x:b x:c .",
                        b"""
                        @prefix sh: <http://www.w3.org/ns/shacl#> .
                        @prefix ex: <http://example.org/> .
                        ex:S a sh:NodeShape; sh:targetNode ex:a;
                            sh:property [ sh:path ex:p; sh:minCount -1 ] .
                        """):
            response = self.post_file("/validation/shapes", "invalid.ttl", invalid)
            self.assertEqual(response.status_code, 400, response.get_data(as_text=True))
            self.assertEqual(store.SHAPES_FILE.read_bytes(), expected_bytes)
            self.assertTrue(isomorphic(store.shapes, expected))
        store.shapes = Graph()
        store.restore()
        self.assertTrue(isomorphic(store.shapes, expected))

    def test_persisting_shapes_that_detect_problems(self):
        self.upload("/data", "FTN_6-model-invalid-shacl.xml")
        response = self.upload("/validation/shapes", "FTN_6-shapes.ttl")
        self.assertFalse(response.json["conforms"])
        self.assertTrue(store.SHAPES_FILE.exists())
        self.assertGreater(len(store.shapes), 0)

    def test_shacl_association_alternative_path_and_enum_datatype(self):
        store.graph.remove((M.T_1_1, CIM["Terminal.ConductingEquipment"], M.PT_1))
        store.graph.add((M.PT_1, CIM["ConductingEquipment.Terminals"], M.T_1_1))
        response = self.upload("/validation", "FTN_6-shapes.ttl")
        self.assertTrue(response.json["conforms"])
        store.graph.set((M.T_1_1, CIM["Terminal.phases"], CIM["PhaseCode.NotAValue"]))
        store.graph.set((M.T_1_1, CIM["ACDCTerminal.sequenceNumber"], Literal("one", datatype=XSD.string)))
        response = self.upload("/validation", "FTN_6-shapes.ttl")
        self.assertFalse(response.json["conforms"])
        self.assertIn("InConstraintComponent", response.json["report"])
        self.assertIn("DatatypeConstraintComponent", response.json["report"])

    def test_external_shacl_sparql_is_rejected(self):
        content = b"""
            @prefix sh: <http://www.w3.org/ns/shacl#> .
            @prefix ex: <http://example.org/> .
            ex:S a sh:NodeShape; sh:targetNode ex:a;
                sh:sparql [ sh:select "SELECT $this WHERE { SERVICE <http://127.0.0.1:1/> { ?s ?p ?o } }" ] .
        """
        response = self.post_file("/validation", "external.ttl", content)
        self.assertEqual(response.status_code, 400, response.get_data(as_text=True))
        self.assertIn("SERVICE", response.json["message"])


if __name__ == "__main__":
    unittest.main()
