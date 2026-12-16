import unittest
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

from core.adaptive import REVISE, Revision, active_trip, revise
from core.catalog import DATA, load_places
from core.chatbot import reply
from core.planner import minutes, transfer, windows
from core.retrieval import Index
from core.trip_tools import PLAN

DEMO = "Buat itinerary Sabtu jam 09.00-15.00 dari Stasiun Bandung untuk 1 orang, mahasiswa, naik angkot, budget Rp100.000, suka sejarah, kembali ke stasiun."


class AdaptiveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index(load_places())
        cls.original = reply(DEMO, [], cls.index)

    def ask(self, question, *more):
        return reply(question, [self.original, *more], self.index)

    def check_plan(self, trip):
        self.assertEqual(trip.tool, REVISE)
        self.assertFalse(trip.issue, trip.issue)
        self.assertLessEqual(trip.total, trip.request.total)
        self.assertEqual(len(set(s.key for s in trip.stops)), len(trip.stops))
        self.assertLessEqual(trip.stops[-1].end + trip.back_minutes, minutes(trip.request.selesai))
        for stop in trip.stops[trip.completed:]:
            place = self.index.places[stop.key]
            if trip.request.tipe:
                self.assertEqual(place.setting.lower(), trip.request.tipe)
            self.assertTrue(any(a <= stop.start < stop.end <= b for a, b in windows(place, trip.request.hari)))

    def test_demo(self):
        first = self.original.trip
        rain = self.ask("Hujan, ganti tempat outdoor jadi indoor.")
        self.check_plan(rain.trip)
        self.assertNotEqual(self.original.result.ids, rain.result.ids)
        self.assertEqual(rain.trip.previous_total, first.total)
        self.assertTrue(any("Dilepas" in note for note in rain.trip.changes))
        tickets = self.ask("Hitung tiket Museum Geologi Sabtu 2 orang", rain)
        cheaper = self.ask("Kalau budget turun jadi Rp75.000?", rain, tickets).trip
        self.check_plan(cheaper)
        self.assertEqual(cheaper.request, first.request.model_copy(update=dict(tipe="indoor", budget=75000)))
        self.assertEqual(first.request.budget, 100000)
        self.assertEqual(rain.trip.stops, cheaper.stops)

    def test_completed_outdoor_and_mode(self):
        original = self.original.trip
        rain = self.ask("Tujuan pertama sudah selesai, sekarang hujan. Ganti naik motor.").trip
        self.check_plan(rain)
        self.assertEqual(rain.completed, 1)
        self.assertEqual(rain.stops[0], original.stops[0])
        self.assertEqual(rain.spent, original.stops[0].tickets + original.stops[0].travel)
        self.assertEqual(rain.request.moda, "motor")
        self.assertEqual(rain.stops[1].depart, original.stops[0].end)
        self.assertEqual((rain.back_minutes, rain.back_cost),
                         transfer(rain.stops[-1].key, original.request.asal, rain.request, self.index.places))

    def test_remaining_budget_and_recovery(self):
        done = self.ask("Tujuan pertama selesai, bujet tinggal Rp15.000")
        self.check_plan(done.trip)
        self.assertEqual(done.trip.completed, 1)
        self.assertEqual(done.trip.request.total, done.trip.spent + 15000)
        bad = self.ask(f"Bujet total turun jadi Rp{done.trip.spent - 1}", done)
        self.assertIn("terpakai", bad.answer)
        self.assertIs(active_trip([self.original, done, bad]), done.trip)
        recovered = self.ask("Ubah anggaran total jadi 75 ribu", done, bad)
        self.check_plan(recovered.trip)
        self.assertEqual(recovered.trip.completed, 1)
        self.assertEqual(recovered.trip.request.total, 75000)

    def test_group_and_one_way(self):
        group = reply(DEMO.replace("1 orang", "2 orang").replace("kembali ke stasiun", "per orang, tanpa kembali"),
                      [], self.index)
        changed = self.ask("Sudah selesai 1 tempat, sisa budget Rp20.000 per orang", group).trip
        self.check_plan(changed)
        self.assertEqual(changed.request.total, changed.spent + 40000)
        self.assertEqual((changed.back_minutes, changed.back_cost), (0, 0))

    def test_late_and_deadline(self):
        delayed = self.ask("Tujuan pertama sudah selesai, telat 30 menit")
        self.check_plan(delayed.trip)
        self.assertEqual(delayed.trip.stops[1].depart, delayed.trip.stops[0].end + 30)
        early = self.ask("Harus pulang jam 13.00", delayed).trip
        self.check_plan(early)
        self.assertEqual(early.request.selesai, "13:00")
        self.assertLess(len(early.stops), len(self.original.trip.stops))
        self.assertTrue(self.ask("Sekarang jam 09.01", delayed).trip.issue)
        self.assertTrue(self.ask("Pulang jam 25.00", delayed).trip.issue)

    def test_skip_and_replace(self):
        skip = self.ask("Lewati tujuan kedua")
        self.check_plan(skip.trip)
        forbidden = self.original.result.ids[1]
        self.assertNotIn(forbidden, skip.result.ids)
        rain = self.ask("Sekarang hujan", skip)
        self.check_plan(rain.trip)
        self.assertNotIn(forbidden, rain.result.ids)
        swap = self.ask("Ganti tujuan kedua dengan Museum Gedung Sate")
        self.check_plan(swap.trip)
        self.assertIn("sate", swap.result.ids)
        self.assertNotIn(forbidden, swap.result.ids)

    def test_lock_prefix_and_return(self):
        done = self.ask("Sudah selesai 2 tempat")
        self.assertEqual(done.trip.stops, self.original.trip.stops)
        for question in ("Sudah selesai 1 tempat", "Lewati tujuan kedua", "Sudah selesai 8 tempat"):
            self.assertTrue(self.ask(question, done).trip.issue)
        last = self.ask("Sudah selesai 4 tempat", done)
        back = last.trip
        self.check_plan(back)
        self.assertEqual(back.stops, self.original.trip.stops)
        exact = revise(back, Revision(budget=back.total), self.index)
        self.check_plan(exact)
        self.assertTrue(revise(back, Revision(budget=back.total - 1), self.index).issue)

    def test_new_request(self):
        self.assertTrue(reply("Revisi itinerary", [], self.index).trip.issue)
        self.assertIsNone(active_trip([]))
        for question in ("Apakah hujan sekarang?", "Besok bakal hujan gak?", "Apa prakiraan cuaca Bandung?"):
            self.assertIsNone(self.ask(question).trip)
        fresh = self.ask(DEMO, self.ask("Hujan"))
        self.assertEqual(fresh.trip.tool, PLAN)
        self.assertEqual(fresh.trip.request.tipe, "")

    @patch("core.chatbot.gemini_client")
    def test_function_and_local_fallback(self, client):
        bound = client.return_value.bind_tools.return_value
        bound.invoke.return_value = Mock(tool_calls=[dict(name=REVISE, args={
            "tipe": "indoor", "budget": 1, "selesai_kunjungan": 3})])
        result = reply("Hujan", [self.original], self.index, "test")
        self.assertEqual(result.engine, "Gemini · Function calling")
        self.assertEqual(client.return_value.bind_tools.call_args.kwargs["tool_choice"], REVISE)
        self.assertEqual(result.trip.request.budget, 100000)
        self.assertEqual(result.trip.completed, 0)
        bound.invoke.side_effect = TimeoutError
        fallback = reply("Hujan", [self.original], self.index, "test")
        self.assertTrue(fallback.failed)
        self.assertEqual(result.trip, fallback.trip)

    @patch("core.chatbot.gemini_client", side_effect=TimeoutError)
    def test_streamlit_chat(self, _):
        app = AppTest.from_file(str(DATA.parent / "app.py"), default_timeout=45).run()
        app.chat_input[0].set_value(DEMO).run()
        next(b for b in app.button if b.label == "Hujan · pilih indoor").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.code[-1].value, REVISE)
        self.assertEqual(app.session_state["turns"][-1].trip.request.tipe, "indoor")
        self.assertEqual(sum(b.label == "Ubah itinerary" for b in app.button), 1)
        next(b for b in app.button if b.label == "Chat baru").click().run()
        self.assertIsNone(active_trip(app.session_state["turns"]))

    def test_combined_constraints(self):
        trip = self.ask("Tujuan pertama sudah selesai, lewati tujuan kedua. "
                        "Sekarang jam 11.00, sisa waktu 3 jam, budget Rp75.000").trip
        self.check_plan(trip)
        self.assertEqual(trip.completed, 1)
        self.assertEqual(trip.request.total, 75000)
        self.assertEqual(minutes(trip.request.selesai), 14 * 60)
        self.assertNotIn(self.original.result.ids[1], [s.key for s in trip.stops])
        rain = self.ask("Ganti tujuan kedua karena sudah hujan").trip
        self.check_plan(rain)
        self.assertEqual(rain.completed, 0)

    @patch("core.chatbot.gemini_client", side_effect=TimeoutError)
    def test_streamlit_form(self, _):
        app = AppTest.from_file(str(DATA.parent / "app.py"), default_timeout=45).run()
        app.chat_input[0].set_value(DEMO).run()
        next(b for b in app.button if b.label == "Ubah itinerary").click().run()
        next(s for s in app.selectbox if s.label.startswith("Sudah selesai")).select_index(1)
        next(s for s in app.selectbox if s.label == "Tujuan berikutnya").select_index(1)
        app.number_input[0].set_value(75000)
        next(b for b in app.button if b.label == "Hitung ulang").click().run()
        self.assertFalse(app.exception)
        result = app.session_state["turns"][-1].trip
        self.check_plan(result)
        self.assertEqual((result.completed, result.request.tipe, result.request.total), (1, "indoor", 75000))
