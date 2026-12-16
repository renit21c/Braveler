import unittest
from dataclasses import replace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from core.adaptive import active_trip, local_times, progress_number, trim_history
from core.catalog import DATA, load_places
from core.chatbot import reply
from core.retrieval import Index

START = ("Buat itinerary Sabtu jam 09.00-15.00 dari Stasiun Bandung untuk 1 mahasiswa "
         "naik angkot, budget 100 ribu, suka sejarah, kembali ke stasiun.")


class MemoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index(load_places())
        cls.start = reply(START, [], cls.index)

    def setUp(self):
        self.history = [self.start]

    def say(self, text):
        turn = reply(text, self.history, self.index)
        self.history.append(turn)
        trim_history(self.history)
        return turn

    def test_casual_conversation(self):
        rain = self.say("Tujuan pertama sudah, sekarang hujan nih").trip
        self.assertEqual(rain.completed, 1)
        self.assertEqual(rain.stops[0], self.start.trip.stops[0])
        self.assertEqual(rain.stops[1].depart, rain.stops[0].end)
        home = self.say("Aku harus pulang jam 1 siang").trip
        self.assertEqual(home.request.selesai, "13:00")
        self.assertEqual(home.request.tipe, "indoor")
        self.assertEqual(home.stops[0], rain.stops[0])
        self.assertEqual(home.spent, rain.spent)
        self.assertLessEqual(home.stops[-1].end + home.back_minutes, 780)
        self.assertIn("13.00", self.say("gimana gimana?").answer)
        self.assertIn("Stasiun Bandung", self.say("hah itu tadi blum selesai permintaanku").answer)
        self.assertEqual(home.stops, self.say("Kalo harus pulang jam 13.00 gimana?").trip.stops)
        self.assertIn("Rp82.000", self.say("Sisa budget berapa?").answer)
        self.assertIsNone(self.say("Pulang jam berapa tadi?").trip)

    def test_time_periods(self):
        for text, expected in [("satu siang", "13:00"), ("1.30 siang", "13:30"),
                               ("3 sore", "15:00"), ("7 malam", "19:00"),
                               ("12 siang", "12:00"), ("12 malam", "00:00"), ("9 pagi", "09:00")]:
            self.assertEqual(local_times(text), expected)
        start = reply(START.replace("09.00-15.00", "9 pagi sampai 3 sore"), [], self.index)
        self.assertEqual(start.trip.request.selesai, "15:00")

    def test_confirmations(self):
        for question in ["tujuan pertama sudah", "yg pertama udh", "tempat ke-1 udah", "yang pertama kelar"]:
            self.assertEqual(progress_number(question), 1)
        for question in ["yang pertama sudah tutup", "tujuan pertama belum", "sekarang sudah hujan",
                         "jam 1 sudah sampai", "ganti tujuan kedua karena sudah hujan"]:
            self.assertIsNone(progress_number(question))

    def test_failed_edit_then_correction(self):
        self.say("Yang pertama udah")
        issue = self.say("Hujan, pulang jam 9 pagi")
        self.assertTrue(issue.trip.issue)
        self.assertIn("09:00", self.say("maksudnya?").answer)
        self.assertIn("belum berhasil", self.say("gimana?").answer)
        fixed = self.say("Maksudku jam satu siang aja").trip
        self.assertFalse(fixed.issue)
        self.assertEqual((fixed.request.selesai, fixed.request.tipe, fixed.completed), ("13:00", "indoor", 1))

    def test_context_survives_long_chat(self):
        rain = self.say("Tujuan pertama sudah, sekarang hujan")
        for _ in range(15):
            self.say("Museum Geologi")
        self.assertEqual(len(self.history), 12)
        self.assertIs(active_trip(self.history), rain.trip)
        self.assertEqual(self.say("Harus pulang jam 1 siang").trip.completed, 1)
        self.history.clear()
        self.assertNotEqual(self.say("gimana").engine, "Itinerary aktif")

    @patch("core.chatbot.gemini_client")
    def test_restore_old_session(self, client):
        missed = self.say("Hujan")
        self.history[-1] = replace(missed, question="Tujuan pertama sudah, sekarang hujan")
        self.say("Harus pulang jam 13.00")
        app = AppTest.from_file(str(DATA.parent / "app.py"), default_timeout=45)
        app.session_state["turns"] = self.history.copy()
        app.run()
        self.assertFalse(app.exception)
        next(b for b in app.button if b.label == "Pulihkan progres").click().run()
        self.assertFalse(app.exception)
        trip = active_trip(app.session_state["turns"])
        self.assertEqual(trip.stops[0], self.start.trip.stops[0])
        self.assertEqual((trip.completed, trip.request.selesai, trip.request.tipe), (1, "13:00", "indoor"))
        self.assertFalse(any(b.label == "Pulihkan progres" for b in app.button))
        app.chat_input[0].set_value("gimana?").run()
        self.assertIn("13.00", app.session_state["turns"][-1].answer)
        client.assert_not_called()
