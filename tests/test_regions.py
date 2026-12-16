import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from core.catalog import DATA, load_places, price_label
from core.retrieval import Index


class RegionalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.places = load_places()
        cls.index = Index(cls.places)

    def test_region_isolation(self):
        for query, region in [
            ("KBB", "Kabupaten Bandung Barat"),
            ("Kab. Bandung Barat", "Kabupaten Bandung Barat"),
            ("Bandung Barat", "Kabupaten Bandung Barat"),
            ("Kabupaten Bandung", "Kabupaten Bandung"),
            ("Kab. Bandung", "Kabupaten Bandung"),
            ("Kota Bandung", "Kota Bandung"),
            ("Cimahi", "Kota Cimahi"),
        ]:
            with self.subTest(query=query):
                expected = [p.id for p in self.places.values() if p.region == region]
                self.assertTrue(expected)
                self.assertCountEqual(self.index.retrieve("Semua destinasi di " + query).ids, expected)

    def test_names(self):
        for place in self.places.values():
            with self.subTest(dest=place.name):
                self.assertEqual(self.index.retrieve(place.name).ids, (place.id,))

    def test_weekend(self):
        find = self.index.retrieve
        weekday = find("Semua wisata Lembang hari Senin maksimal Rp70 ribu")
        weekend = find("Semua wisata Lembang hari Minggu maksimal Rp70 ribu")
        self.assertIn("zoo", weekday.ids)
        self.assertNotIn("zoo", weekend.ids)
        self.assertNotIn("bosscha", weekend.ids)
        self.assertIn("Rp85.000", find("Lembang Park Zoo hari Sabtu").text)
        self.assertEqual(price_label(self.places["stone"]), "Rp14.000–Rp25.000")

    def test_area_and_paging(self):
        find = self.index.retrieve
        first = find("Wisata di Ciwidey")
        self.assertIn("putih", first.ids)
        self.assertIn("upas", first.ids)
        self.assertEqual(self.places["putih"].area, "Pasirjambu")
        more = find("Lihat lainnya", first)
        self.assertTrue(more.ids)
        self.assertFalse(set(first.ids) & set(more.ids))
        self.assertTrue(all("Ciwidey" in self.places[k].zone for k in more.ids))
        switched = find("Kalau di KBB?", first)
        self.assertTrue(switched.ids)
        self.assertTrue(all(self.places[k].region == "Kabupaten Bandung Barat" for k in switched.ids))
        self.assertIn("Kabupaten Bandung Barat", find("Alamatnya di mana?", find("Bosscha")).text)
        self.assertEqual(find("Semua wisata Pangalengan").ids, tuple(
            p.id for p in self.places.values() if p.area == "Pangalengan"))

    @patch("core.chatbot.gemini_client", side_effect=TimeoutError)
    def test_region_button(self, _client):
        app = AppTest.from_file(str(DATA.parent / "app.py"), default_timeout=30).run()
        next(b for b in app.button if b.label.startswith("Bandung Barat")).click().run()
        self.assertFalse(app.exception)
        first = app.session_state["turns"][-1].result
        self.assertGreater(len(first.ids), 10)
        app.chat_input[0].set_value("Nomor 4").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["turns"][-1].result.ids, (first.ids[3],))
