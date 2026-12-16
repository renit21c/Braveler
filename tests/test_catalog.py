import csv
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

from streamlit.testing.v1 import AppTest

from core.catalog import DATA, load_places
from core.retrieval import Index


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.places = load_places()

    def test_filters(self):
        index = Index(self.places)
        for query, expected in [
            ("Wisata alam di Kota Bandung", ["baksil", "teras"]),
            ("Museum gratis", ["kaa", "pos", "kota"]),
            ("Semua spot foto di Kota Bandung", ["braga", "baksil", "asia", "kiara"]),
            ("Museum di bawah Rp5.000", ["kaa", "pos", "kota"]),
            ("Museum maksimal 3rb untuk mahasiswa", ["geologi", "kaa", "pos"]),
            ("Berapa tiket Museum Geologi?", ["geologi"]),
            ("Taman Sejarah Bandung", ["sejarah"]),
            ("Museum outdoor", []),
            ("Berapa panjang antrean di Braga sekarang?", []),
            ("Cara memperbaiki laptop?", []),
        ]:
            with self.subTest(query=query):
                self.assertCountEqual(index.retrieve(query).ids, expected)

    def test_empty_price_is_not_free(self):
        with TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.csv"
            source = (DATA / "destinations.csv").read_text(encoding="utf-8")
            bad.write_text(source.replace(",5000,3000,", ",,3000,"), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_places(bad)

    def test_transport(self):
        with (DATA / "transportation.csv").open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                self.assertIn(row["origin_id"], self.places)
                self.assertIn(row["destination_id"], self.places)
                self.assertGreater(int(row["minutes"]), 0)
                self.assertGreaterEqual(int(row["cost_idr"]), 0)

    @patch("core.chatbot.gemini_client", side_effect=TimeoutError)
    def test_chat(self, client):
        app = AppTest.from_file(str(DATA.parent / "app.py"), default_timeout=30).run()
        self.assertFalse(app.exception)
        next(b for b in app.button if b.label == "Museum gratis").click().run()
        self.assertEqual(len(app.chat_message), 2)
        app.chat_input[0].set_value("Jam buka Museum Geologi?").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.chat_message), 4)
        self.assertTrue(any("09.00" in m.value for m in app.markdown))
        app.button[0].click().run()
        self.assertEqual(len(app.chat_message), 0)

    @patch.dict("os.environ", GEMINI_API_KEY="test-only")
    @patch("core.chatbot.gemini_client")
    def test_retry_and_rerun(self, client):
        client.side_effect = TimeoutError
        app = AppTest.from_file(str(DATA.parent / "app.py"), default_timeout=30).run()
        app.chat_input[0].set_value("Museum Geologi").run()
        self.assertTrue(app.warning)
        self.assertFalse(app.exception)
        client.side_effect = None
        client.return_value.invoke.return_value.text = "Museum Geologi punya koleksi fosil."
        next(b for b in app.button if b.label == "Coba lagi").click().run()
        app.run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)
        self.assertEqual(len(app.chat_message), 2)
        self.assertEqual(client.call_count, 2)
        self.assertEqual(app.session_state["turns"][0].engine, "Gemini · RAG")
