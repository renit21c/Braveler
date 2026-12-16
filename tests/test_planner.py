import unittest
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

from core.catalog import DATA, load_places
from core.chatbot import reply
from core.planner import DAYS, Request, run_tool, windows, transfer, travel_data
from core.retrieval import Index
from core.trip_tools import PLAN, COST

DEMO = "Buat itinerary Sabtu jam 09.00–15.00 dari Stasiun Bandung untuk 1 orang, mahasiswa, naik angkot, budget Rp100.000, suka sejarah, kembali ke stasiun."


class PlannerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.places = load_places()
        cls.index = Index(cls.places)

    def plan(self, **params):
        args = dict(hari="sabtu", mulai="09:00", selesai="15:00", asal="Stasiun Bandung",
                    moda="angkot", orang=1, budget=100000)
        return run_tool(PLAN, Request(**{**args, **params}), self.index)

    def test_data(self):
        _, areas = travel_data()
        for p in self.places.values():
            self.assertIn(p.area, areas)
            self.assertTrue(any(windows(p, d) for d in DAYS))
            for day in p.closed_days:
                self.assertFalse(windows(p, day))

    def test_exact_cost_and_deadline(self):
        args = dict(tujuan=["Museum Geologi"], pengunjung="mahasiswa", kembali=True)
        trip = self.plan(**args)
        self.assertFalse(trip.issue)
        # 25 + 15 minutes one way, 90 minutes inside, return by 11:50.
        self.assertEqual(trip.stops[0].end + trip.back_minutes, 710)
        self.assertEqual(trip.total, 15000)
        self.assertTrue(self.plan(**args, budget=14999).issue)
        self.assertTrue(self.plan(**args, selesai="11:49").issue)
        self.assertFalse(self.plan(**args, selesai="11:50", budget=15000).issue)

    def test_break_and_closed(self):
        trip = self.plan(mulai="11:00", tujuan=["Museum KAA"])
        self.assertFalse(trip.issue)
        self.assertEqual(trip.stops[0].start, 780)
        self.assertTrue(self.plan(hari="jumat", tujuan=["Museum Geologi"]).issue)
        self.assertTrue(self.plan(mulai="15:00", selesai="14:00").issue)
        self.assertTrue(self.plan(mulai="24:60").issue)
        self.assertTrue(self.plan(tujuan=["Belum terdaftar"]).issue)

    def test_group_and_fares(self):
        args = dict(orang=2, budget=11000, tujuan=["Museum Geologi"])
        self.assertTrue(self.plan(**args, basis="total").issue)
        trip = self.plan(**args, basis="per orang")
        self.assertEqual(trip.total, 22000)
        self.assertEqual(trip.request.total, 22000)
        self.assertEqual(transfer("braga", "kaa", Request(moda="jalan kaki"), self.places), (15, 0))
        self.assertIsNone(transfer("braga", "zoo", Request(moda="jalan kaki"), self.places))
        self.assertEqual(self.plan(tujuan=["Stone Garden"], selesai="19:00").tickets, 25000)

    def test_example(self):
        turn = reply(DEMO, [], self.index)
        trip = turn.trip
        self.assertFalse(trip.issue)
        self.assertTrue(trip.request.kembali)
        self.assertLessEqual(trip.total, trip.request.total)
        self.assertLessEqual(trip.stops[-1].end + trip.back_minutes, 900)
        self.assertEqual(len(set(turn.result.ids)), len(trip.stops))
        self.assertEqual(trip.travel, sum(s.travel for s in trip.stops) + trip.back_cost)
        for s in trip.stops:
            self.assertTrue(any(a <= s.start < s.end <= b for a, b in windows(self.places[s.key], "sabtu")))

    def test_clarify_and_complete(self):
        first = reply("Buat itinerary Sabtu budget Rp100.000", [], self.index)
        self.assertIn("titik awal", first.answer)
        second = reply("Dari Stasiun Bandung, 1 orang jam 09.00-15.00 naik angkot suka sejarah",
                       [first], self.index)
        self.assertTrue(second.trip.stops)
        self.assertEqual(second.trip.request.budget, 100000)
        self.assertIsNone(reply("batal", [first], self.index).trip)

    @patch("core.chatbot.gemini_client")
    def test_function_dispatch(self, client):
        bound = client.return_value.bind_tools.return_value
        bound.invoke.return_value = Mock(tool_calls=[dict(name=COST, args={
            "tujuan": ["Museum Geologi", "Museum Gedung Sate"], "hari": "sabtu",
            "orang": 2, "pengunjung": "mahasiswa"})])
        question = "Hitung tiket Museum Geologi dan Museum Gedung Sate Sabtu 2 mahasiswa"
        t = reply(question, [], self.index, "test")
        self.assertEqual(t.engine, "Gemini · Function calling")
        self.assertEqual(t.trip.tickets, 16000)
        self.assertEqual(t.trip.travel, 0)
        bound.invoke.return_value = Mock(tool_calls=[dict(name="other", args={})])
        fallback = reply(question, [], self.index, "test")
        self.assertTrue(fallback.failed)
        self.assertEqual(fallback.trip.total, 16000)

    @patch("core.chatbot.gemini_client", side_effect=TimeoutError)
    def test_chat(self, _):
        app = AppTest.from_file(str(DATA.parent / "app.py"), default_timeout=30).run()
        app.chat_input[0].set_value(DEMO).run()
        self.assertFalse(app.exception)
        self.assertTrue(app.session_state["turns"][0].trip.stops)
        self.assertEqual(len(app.chat_message), 2)
        self.assertEqual(app.code[0].value, PLAN)
