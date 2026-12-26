import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import Dataset, Graph, Namespace, RDF, URIRef
from rdflib.compare import isomorphic

from app import create_app
from application import store
from application.cim_profile.cim_profile import CIMProfile
from application.cim_profile.conformance import check_model

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CIM = Namespace("http://iec.ch/TC57/CIM100#")
M = Namespace(store.BASE_URI + "#")


class PhaseOneTests(unittest.TestCase):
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

    def upload(self, route, filename, data):
        return self.client.post(
            route,
            data={"file": (io.BytesIO(data), filename)},
            content_type="multipart/form-data",
        )

    def upload_profile(self):
        response = self.upload("/profiles", "FTN_6.rdf", (FIXTURES / "FTN_6.rdf").read_bytes())
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertEqual(response.json["concrete_classes"], 5)

    def upload_model(self):
        response = self.upload("/data", "FTN_6-model.xml", (FIXTURES / "FTN_6-model.xml").read_bytes())
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertEqual(response.json["warnings"], [])

    def test_health(self):
        self.assertEqual(self.client.get("/health").json, {"status": "ok"})

    def test_profile_and_snippets(self):
        self.upload_profile()
        exported = self.client.get("/profiles")
        self.assertTrue(isomorphic(Graph().parse(data=exported.data, format="xml"), store.profile.graph))
        expected = {CIM.ConnectivityNode, CIM.Terminal, CIM.PowerTransformer,
                    CIM.PowerTransformerEnd, CIM.RatioTapChanger}
        self.assertEqual(set(store.profile.concrete_classes()), expected)
        response = self.client.get("/profiles/snippets?use_types=true")
        self.assertEqual(response.status_code, 200)
        # Template deliberately has empty typed literals; XML syntax should still be valid.
        import xml.etree.ElementTree as ET
        root = ET.fromstring(response.data)
        self.assertEqual(len(root), 5)
        self.assertIn(b'rdf:datatype=', response.data)
        response = self.client.get("/profiles/snippets?use_types=false")
        self.assertNotIn(b'rdf:datatype=', response.data)

    def test_model_and_all_exports(self):
        self.upload_profile()
        self.upload_model()
        for cls in store.profile.concrete_classes():
            self.assertGreaterEqual(len(set(store.graph.subjects(RDF.type, cls))), 4)
        self.assertEqual(check_model(store.profile, store.graph), ([], []))
        for suffix, fmt in (("xml", "xml"), ("ttl", "turtle"), ("nt", "nt"),
                            ("trig", "trig"), ("nq", "nquads")):
            with self.subTest(format=suffix):
                response = self.client.get("/data/" + suffix)
                self.assertEqual(response.status_code, 200)
                if suffix in ("trig", "nq"):
                    dataset = Dataset(default_union=True)
                    dataset.parse(data=response.data, format=fmt)
                    graph = Graph()
                    graph += dataset.graph(URIRef(store.BASE_URI))
                else:
                    graph = Graph().parse(data=response.data, format=fmt, publicID=store.BASE_URI)
                self.assertTrue(isomorphic(graph, store.graph), suffix)
        # Turtle and N-Triples can be re-uploaded with no change to model content.
        original = Graph()
        original += store.graph
        for suffix in ("ttl", "nt"):
            exported = self.client.get("/data/" + suffix)
            response = self.upload("/data", "roundtrip." + suffix, exported.data)
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
            self.assertTrue(isomorphic(original, store.graph))
        self.assertTrue(store.MODEL_FILE.exists())
        self.assertTrue(store.PROFILE_FILE.exists())

    def test_invalid_upload_does_not_replace_network(self):
        self.upload_profile()
        self.upload_model()
        old = set(store.graph)
        invalid = b'<http://example.org/model#bad> a <http://iec.ch/TC57/CIM100#UnknownClass> .'
        for filename, content in (("bad.ttl", invalid), ("bad.xml", b"<broken"), ("bad.json", b"{}")):
            response = self.upload("/data", filename, content)
            self.assertEqual(response.status_code, 400, response.get_data(as_text=True))
            self.assertEqual(set(store.graph), old)
        self.assertEqual(self.client.get("/data/json").status_code, 400)

    def test_model_restore_and_both_association_ends(self):
        self.upload_profile()
        self.upload_model()
        previous = set(store.graph)
        store.graph = Graph()
        store.profile = CIMProfile()
        store.restore()
        self.assertEqual(set(store.graph), previous)
        store.graph.add((M.PTE_1_1, CIM["TransformerEnd.RatioTapChanger"], M.RTC_1))
        self.assertEqual(check_model(store.profile, store.graph), ([], []))


if __name__ == "__main__":
    unittest.main()
