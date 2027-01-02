import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import Graph, Namespace, Literal, RDF
from rdflib.namespace import XSD
from app import create_app
from application import store, reports_cache
from application.cim_profile.cim_profile import CIMProfile

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CIM = Namespace("http://iec.ch/TC57/CIM100#")
M = Namespace(store.BASE_URI + "#")
DIFF = FIXTURES / "differences"


class FinalPhaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        directory = Path(self.tmp.name)
        state = patch.multiple(
            store, STORAGE=directory, MODEL_FILE=directory / "model.nt",
            PROFILE_FILE=directory / "profile.rdf", HISTORY_FILE=directory / "history.json",
            SHAPES_FILE=directory / "shapes.ttl", DIFFERENCES=directory / "differences",
            graph=Graph(), profile=CIMProfile(), history=[], shapes=Graph(),
        )
        state.start()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(state.stop)
        reports_cache.clear()
        self.addCleanup(reports_cache.clear)
        self.client = create_app().test_client()
        for path, file in [("/profiles", FIXTURES / "FTN_6.rdf"), ("/data", FIXTURES / "FTN_6-model.xml")]:
            self.assertEqual(self.post(path, file).status_code, 200)

    def post(self, path, file, data=None):
        return self.client.post(path, data={"file": (io.BytesIO(file.read_bytes() if data is None else data), file.name)},
                                content_type="multipart/form-data")

    def shapes(self):
        self.assertEqual(self.post("/validation/shapes", FIXTURES / "FTN_6-shapes.ttl").status_code, 200)

    def forward(self, name="01-valid-rename.xml"):
        r = self.post("/differences/forward", DIFF / name)
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        return r.json

    def check(self, name):
        r = self.post("/differences", DIFF / name)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return r.json

    def test_preview_does_not_change_model_or_history(self):
        self.shapes()
        original = set(store.graph)
        result = self.check("01-valid-rename.xml")
        self.assertTrue(result["valid"])
        self.assertTrue(result["shacl_checked"])
        self.assertEqual((result["forward"], result["reverse"], result["preconditions"]), (1, 1, 1))
        self.assertEqual(set(store.graph), original)
        self.assertEqual(store.history, [])
        self.assertFalse(store.DIFFERENCES.exists())

    def test_apply_and_reverse_chain_exactly(self):
        original = set(store.graph)
        self.shapes()
        self.assertEqual(self.forward()["version"], str(M.FTN6_v2))
        self.assertEqual(store.graph.value(M.PT_1, CIM["IdentifiedObject.name"]), Literal("Transformator 1 - obnovljen"))
        self.assertEqual(self.forward("02-valid-rated-u.xml")["version"], str(M.FTN6_v3))
        self.assertEqual(store.graph.value(M.PTE_1_1, CIM["PowerTransformerEnd.ratedU"]), Literal("115000.0", datatype=XSD.float))
        self.assertEqual(self.client.post("/differences/reverse").json["version"], str(M.FTN6_v2))
        self.assertEqual(self.client.post("/differences/reverse").json["version"], str(M.FTN6_v1))
        self.assertEqual(set(store.graph), original)
        self.assertEqual(self.client.post("/differences/reverse").status_code, 409)

    def test_invalid_differences_leave_no_partial_updates(self):
        self.shapes()
        original = set(store.graph)
        before_history = store.HISTORY_FILE.read_bytes()
        for file, expected in [("invalid-shacl.xml", "SHACL"), ("invalid-version.xml", "supersedes"),
                               ("invalid-precondition.xml", "Precondition"), ("invalid-profile.xml", "not in the profile")]:
            with self.subTest(file=file):
                preview = self.check(file)
                self.assertFalse(preview["valid"])
                self.assertIn(expected, " ".join(preview["errors"]))
                r = self.post("/differences/forward", DIFF / file)
                self.assertEqual(r.status_code, 409)
                self.assertEqual(set(store.graph), original)
                self.assertEqual(store.HISTORY_FILE.read_bytes(), before_history)
        self.assertEqual(store.history, [])
        self.assertFalse(store.DIFFERENCES.exists())

    def test_missing_removal_and_existing_addition_rejected(self):
        original = (DIFF / "01-valid-rename.xml").read_bytes()
        wrong_old = original.replace(b"Transformator 1</cim:IdentifiedObject.name>", b"wrong old</cim:IdentifiedObject.name>")
        r = self.post("/differences", DIFF / "01-valid-rename.xml", wrong_old)
        self.assertIn("Triple to remove not found", " ".join(r.json["errors"]))
        existing = original.replace(b"Transformator 1 - obnovljen", b"Transformator 2").replace(
            b'<rdf:Description rdf:about="#PT_1">\n                <cim:IdentifiedObject.name>Transformator 2',
            b'<rdf:Description rdf:about="#PT_2">\n                <cim:IdentifiedObject.name>Transformator 2')
        r = self.post("/differences", DIFF / "01-valid-rename.xml", existing)
        self.assertIn("Triple to add already exists", " ".join(r.json["errors"]))

    def test_malformed_empty_duplicate_and_replayed_models(self):
        r = self.post("/differences", DIFF / "01-valid-rename.xml", b"not xml")
        self.assertEqual(r.status_code, 400)
        original = (DIFF / "01-valid-rename.xml").read_bytes()
        empty = original.replace(b"forwardDifferences", b"ignoredForward").replace(b"reverseDifferences",b"ignoredReverse")
        r = self.post("/differences", DIFF / "01-valid-rename.xml", empty)
        self.assertFalse(r.json["valid"])
        self.forward()
        r = self.post("/differences/forward", DIFF / "01-valid-rename.xml")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(len(store.history), 1)

    def test_persisted_history_and_restore(self):
        self.forward()
        self.forward("02-valid-rated-u.xml")
        changed = set(store.graph)
        r = self.client.get("/history?limit=1&offset=1")
        self.assertEqual(r.headers["X-Total-Count"], "2")
        self.assertEqual(r.json[0]["id"], str(M.FTN6_v3))
        store.restore()
        self.assertEqual(set(store.graph), changed)
        self.assertEqual(store.version(), str(M.FTN6_v3))
        self.client.post("/differences/reverse")
        reverted = set(store.graph)
        store.restore()
        self.assertEqual(set(store.graph), reverted)
        self.assertEqual(store.version(), str(M.FTN6_v2))
        self.assertEqual(len(store.history), 1)

    def test_failed_history_commit_keeps_graph_unchanged(self):
        original = set(store.graph)
        with patch.object(store, "save_history", side_effect=OSError("simulated failure")):
            r = self.post("/differences/forward", DIFF / "01-valid-rename.xml")
        self.assertEqual(r.status_code, 500)
        self.assertEqual(set(store.graph), original)
        self.assertEqual(store.history, [])
        store.restore()
        self.assertEqual(set(store.graph), original)

    def test_changes_and_reverse_invalidate_cache(self):
        self.client.get("/reports/type-counts")
        self.assertIsNotNone(reports_cache.get(store.version(), "type-counts"))
        self.forward()
        self.assertIsNone(reports_cache.get(str(M.FTN6_v1), "type-counts"))
        self.client.get("/reports/type-counts")
        self.client.post("/differences/reverse")
        self.assertIsNone(reports_cache.get(str(M.FTN6_v2), "type-counts"))

    def test_reification_and_uri_association(self):
        content = b'''<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
            xmlns:dm="http://iec.ch/TC57/61970-552/DifferenceModel/1#"
            xmlns:md="http://iec.ch/TC57/61970-552/ModelDescription/1#">
            <dm:DifferenceModel rdf:about="#reified">
            <md:Model.created>2026-12-29T12:00:00Z</md:Model.created>
            <md:Model.Supersedes rdf:resource="#FTN6_v1"/>
            <dm:forwardDifferences><rdf:Statement>
            <rdf:subject rdf:resource="#T_1_1"/>
            <rdf:predicate rdf:resource="http://iec.ch/TC57/CIM100#Terminal.ConnectivityNode"/>
            <rdf:object rdf:resource="#CN_3"/>
            </rdf:Statement></dm:forwardDifferences>
            <dm:reverseDifferences><rdf:Statement>
            <rdf:subject rdf:resource="#T_1_1"/>
            <rdf:predicate rdf:resource="http://iec.ch/TC57/CIM100#Terminal.ConnectivityNode"/>
            <rdf:object rdf:resource="#CN_1"/>
            </rdf:Statement></dm:reverseDifferences>
            </dm:DifferenceModel></rdf:RDF>'''
        r = self.post("/differences/forward", DIFF / "01-valid-rename.xml", content)
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        self.assertEqual(store.graph.value(M.T_1_1, CIM["Terminal.ConnectivityNode"]), M.CN_3)
        self.assertEqual(self.client.post("/differences/reverse").status_code, 201)
        self.assertEqual(store.graph.value(M.T_1_1, CIM["Terminal.ConnectivityNode"]), M.CN_1)

    def test_incremental_validation_uses_focus_and_catches_invalid_voltage(self):
        from application.shacl_validator import shacl_validator as validator
        self.shapes()
        self.assertTrue(store.shacl_valid)
        with patch.object(validator, "_validate", wraps=validator._validate) as run:
            result = self.check("invalid-shacl.xml")
        self.assertFalse(result["valid"])
        self.assertIn("SHACL", " ".join(result["errors"]))
        focus = run.call_args.kwargs["focus_nodes"]
        self.assertIn(M.PTE_1_1, focus)
        self.assertLess(len(focus), 28)

    def test_unbounded_shape_falls_back_to_full_validation(self):
        from application.shacl_validator import shacl_validator as validator
        sh = Namespace("http://www.w3.org/ns/shacl#")
        store.shapes = Graph().parse(data="""
            @prefix sh: <http://www.w3.org/ns/shacl#> .
            @prefix ex: <http://example.org/model#> .
            @prefix cim: <http://iec.ch/TC57/CIM100#> .
            ex:S a sh:NodeShape; sh:targetClass cim:PowerTransformer;
                  sh:property [sh:path [sh:zeroOrMorePath cim:Equipment.inService]; sh:minCount 1] .
        """, format="turtle")
        store.shacl_valid = True
        with patch.object(validator, "_validate", wraps=validator._validate) as run:
            result = self.check("01-valid-rename.xml")
        self.assertTrue(result["valid"])
        self.assertNotIn("focus_nodes", run.call_args.kwargs)

    def test_dashboard_and_demo_workflow(self):
        self.assertIn("Topologija mreže", self.client.get("/").get_data(as_text=True))
        self.assertEqual(self.client.get("/static/dashboard.js").status_code, 200)
        self.assertEqual(self.client.get("/static/dashboard.css").status_code, 200)
        self.forward()
        result = self.client.post("/ui/demo")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["version"], str(M.FTN6_v1))
        self.assertEqual(len(result.json["resources"]), 28)
        self.assertTrue(result.json["has_shapes"])
        self.assertEqual(result.json["history_count"], 0)
        self.assertGreater(len(result.json["links"]), 0)
        self.assertEqual(self.client.get("/ui/state").json, result.json)

    def test_reset_with_new_full_model(self):
        self.forward()
        r = self.post("/data", FIXTURES / "FTN_6-model.xml")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(store.history, [])
        self.assertEqual(store.version(), str(M.FTN6_v1))
        self.assertEqual(self.client.post("/differences/reverse").status_code, 409)
        store.restore()
        self.assertEqual(store.version(), str(M.FTN6_v1))


if __name__ == "__main__":
    unittest.main()
