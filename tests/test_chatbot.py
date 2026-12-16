import unittest
from unittest.mock import patch

from google.genai import types
from langchain_core.messages import AIMessage

from core.catalog import load_places
from core.chatbot import reply
from core.retrieval import Index


class ConversationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index(load_places())

    def test_follow_up_by_position_and_visitor(self):
        first = reply("Museum gratis", [], self.index)
        second = reply("Yang kedua buka jam berapa?", [first], self.index)
        self.assertEqual(second.result.ids, (first.result.ids[1],))
        self.assertIn("09.00", second.answer)
        third = reply("Alamatnya di mana?", [first, second], self.index)
        self.assertEqual(third.result.ids, second.result.ids)
        self.assertFalse(reply("Yang kedua?", [], self.index).result.ids)
        museum = reply("Museum Geologi", [], self.index)
        price = reply("Kalau tiketnya untuk mahasiswa?", [museum], self.index)
        self.assertIn("Rp3.000", price.answer)

    def test_retrieval_and_filters(self):
        result = self.index.retrieve("Mau lihat koleksi perangko")
        self.assertEqual(result.ids, ("pos",))
        self.assertGreater(result.scores[0], 0)
        self.assertFalse(self.index.retrieve("Museum Geologi di bawah Rp5.000").ids)
        self.assertFalse(self.index.retrieve("Museum Sri Baduga maksimal 2rb untuk mahasiswa").ids)
        self.assertTrue(self.index.retrieve("Museum Sri Baduga maksimal 2rb untuk pelajar").ids)
        self.assertEqual(len(self.index.retrieve("Semua destinasi").ids), len(self.index.places))
        first = reply("Museum indoor", [], self.index)
        other = reply("Yang gratis saja", [first], self.index)
        self.assertTrue(other.result.ids)
        for key in other.result.ids:
            p = self.index.places[key]
            self.assertEqual((p.category, p.setting, p.ticket_idr), ("Museum", "Indoor", 0))

    @patch("core.chatbot.gemini_client")
    def test_limits(self, create):
        first = reply("Museum gratis", [], self.index)
        for query in ["Di sana bagusnya ke mana?", "Cara memasak nasi?",
                      "Berapa antrean di Museum Geologi sekarang?", "Jam bukanya?",
                      "Ada parkir di Jalan Braga?", "Museum outdoor"]:
            with self.subTest(query=query):
                self.assertFalse(reply(query, [first], self.index, "test").result.ids)
        create.assert_not_called()

    @patch("google.genai.models.Models.generate_content")
    def test_langchain_request_with_mocked_google_sdk(self, generate):
        text = "Museum Pos Indonesia cocok untuk melihat koleksi perangko."
        generate.return_value = types.GenerateContentResponse(candidates=[
            types.Candidate(content=types.Content(role="model", parts=[types.Part(text=text)]),
                            finish_reason="STOP")])
        first = reply("Museum gratis", [], self.index)
        result = reply("Yang kedua", [first], self.index, "test")
        generate.assert_called_once()
        self.assertEqual(result.engine, "Gemini · RAG")
        self.assertEqual(result.answer, text)
        prompt = str(generate.call_args.kwargs["contents"])
        self.assertIn(first.question, prompt)
        self.assertIn(first.answer, prompt)
        self.assertIn("Museum Pos Indonesia", prompt)
        self.assertNotIn("Museum Geologi", prompt)

    @patch("core.chatbot.gemini_client")
    def test_fallback(self, create):
        for response in [AIMessage(content="Rp99.999"), AIMessage(content=""),
                         AIMessage(content="https://example.org")]:
            create.return_value.invoke.return_value = response
            self.assertTrue(reply("Museum Geologi", [], self.index, "test").failed)
        create.return_value.invoke.side_effect = TimeoutError("secret-token")
        result = reply("Museum Geologi", [], self.index, "test")
        self.assertTrue(result.failed)
        self.assertIn("Rp5.000", result.answer)
        self.assertNotIn("secret-token", repr(result))
