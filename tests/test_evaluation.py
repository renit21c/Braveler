import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from core.catalog import DATA, load_places
from core.chatbot import reply
from core.planner import Request, run_tool
from core.retrieval import Index
from core.trip_tools import PLAN
from evaluate import CASES, evaluate


class EvaluationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index(load_places())

    def test_six_scenarios(self):
        results, matches, count = evaluate(self.index)
        self.assertEqual(len(results), 6)
        self.assertEqual((matches, count), (3, 3))
        for title, _, turns, flags in results:
            with self.subTest(title=title):
                self.assertTrue(all(flags), [t.answer for t in turns])

    def test_clarification_in_either_order(self):
        for msgs in (["Dari Sumur Bandung", "Maksimal Rp10.000"],
                     ["10 ribu", "Sumur Bandung"], ["Dari Sumur Bandung budget 10rb"]):
            history = []
            for msg in [CASES[3][1][0], *msgs]:
                history.append(reply(msg, history, self.index))
            self.assertTrue(all(not t.result.ids for t in history[:-1]))
            result = history[-1].result
            self.assertTrue(result.ids)
            self.assertEqual(result.filters.budget, 10000)
            for key in result.ids:
                self.assertEqual(self.index.places[key].area, "Sumur Bandung")
                self.assertLessEqual(self.index.places[key].ticket_idr, 10000)

    def test_arrival_after_closing(self):
        req = Request(hari="sabtu", asal="Stasiun Bandung", moda="angkot", orang=1,
                      pengunjung="mahasiswa", mulai="14:30", selesai="20:00",
                      budget=200000, tujuan=["Museum Geologi"])
        trip = run_tool(PLAN, req, self.index)
        self.assertFalse(trip.stops)
        self.assertTrue(trip.issue)

    @patch("core.chatbot.gemini_client")
    def test_incomplete_catalog_claim(self, client):
        client.return_value.invoke.return_value.text = "Semua museum di katalog ini gratis."
        turn = reply(CASES[0][1][0], [], self.index, "test")
        self.assertTrue(turn.failed)
        self.assertTrue(turn.result.remaining)
        self.assertNotIn("Semua museum", turn.answer)

    @patch("core.chatbot.gemini_client")
    def test_partial_result_count(self, client):
        client.return_value.invoke.return_value.text = "Ini 3 dari 7 pilihan museum."
        turn = reply(CASES[0][1][0], [], self.index, "test")
        self.assertFalse(turn.failed)
        self.assertEqual(len(turn.result.ids) + len(turn.result.remaining), 7)

    @patch("core.chatbot.gemini_client", side_effect=TimeoutError)
    def test_prices_and_sources_on_cards(self, _):
        app = AppTest.from_file(str(DATA.parent / "app.py"), default_timeout=45).run()
        app.chat_input[0].set_value(CASES[0][1][0]).run()
        self.assertFalse(app.exception)
        markdown = "\n".join(m.value for m in [*app.markdown, *app.caption])
        for key in app.session_state["turns"][0].result.ids:
            p = self.index.places[key]
            self.assertIn(p.price_url or p.source_url, markdown)
        self.assertIn("Rp5.000", markdown)
        self.assertIn("Gratis", markdown)
