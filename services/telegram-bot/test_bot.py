import unittest
from unittest.mock import patch

import bot


class TelegramBotHelpersTest(unittest.TestCase):
    def test_tts_model(self):
        self.assertEqual(bot.tts_model("en"), "flux-priya-en")
        self.assertEqual(bot.tts_model("hi"), "flux-anjali-hi")
        self.assertEqual(bot.tts_model("mr"), "flux-sneha-mr")

    def test_voice_payload(self):
        payload = bot.voice_payload({"voice": {"file_id": "abc", "mime_type": "audio/ogg"}})
        self.assertEqual(payload["file_id"], "abc")
        self.assertIsNone(bot.voice_payload({"text": "hello"}))

    def test_speech_language_uses_deepgram_code(self):
        self.assertEqual(bot.speech_language("hello", ["hi"]), "en")
        self.assertEqual(bot.speech_language("मेरे यहाँ पानी नहीं आ रहा", ["hi"]), "hi")
        self.assertEqual(bot.speech_language("माझ्या भागात पाणी नाही", ["hi"]), "mr")

    def test_transcript_score_prefers_place_and_issue(self):
        weak = bot.transcript_score("Railway station जवळ मोठा खड्डा है.")
        strong = bot.transcript_score("नांदेड रेल्वे station जवळ मोठा खड्डा आहे.")
        self.assertGreater(strong, weak)

    def test_clean_transcript_fixes_common_stt_mistakes(self):
        self.assertEqual(
            bot.clean_transcript("There is a large porthole near Nan Dead Railway Station."),
            "There is a large pothole near Nanded Railway Station.",
        )
        self.assertEqual(
            bot.clean_transcript("नामदेव railway station के पास बड़ा गद्दा है."),
            "नांदेड railway station के पास बड़ा गड्ढा है.",
        )

    def test_detect_lang(self):
        self.assertEqual(bot.detect_lang("pothole near station"), "en")
        self.assertEqual(bot.detect_lang("मेरे यहाँ पानी नहीं आ रहा"), "hi")
        self.assertEqual(bot.detect_lang("माझ्या भागात पाणी नाही"), "mr")

    def test_draft_summary_includes_place_and_confirm(self):
        text = bot.draft_summary(
            {
                "category_label": "Roads and Infrastructure / Potholes / damaged roads",
                "broad_location_taluka": "Nanded",
                "scrubbed_summary": "Large pothole near the railway station.",
            },
            "en",
        )
        self.assertIn("Nanded", text)
        self.assertIn("YES", text)

    def test_citizen_reply_prefers_api_message(self):
        text = bot.citizen_reply(
            {
                "status": "NEEDS_INFO",
                "citizen_message": "Please tell me the taluka and landmark.",
                "questions": ["old question"],
            },
            "en",
        )
        self.assertEqual(text, "Please tell me the taluka and landmark.")

    def test_format_status_includes_new_fields(self):
        text = bot.format_status(
            {
                "grievance_id": "GRV-2026-000020",
                "status": "WAITING_ON_DEPT",
                "category_label": "Roads and Infrastructure — Potholes / damaged roads",
                "broad_location_taluka": "Nanded",
            },
            "en",
        )
        self.assertIn("WAITING ON DEPT", text)
        self.assertIn("Nanded", text)

    def test_default_api_is_live_cloudfront(self):
        self.assertEqual(bot.DEFAULT_API, "https://dq8boqvd8dkmu.cloudfront.net")

    def test_api_error_text_hides_html_gateway_pages(self):
        html = "<!DOCTYPE HTML><HTML><BODY>504 Gateway Timeout ERROR</BODY></HTML>"
        self.assertEqual(bot.api_error_text({"detail": html}, "en"), bot.t("error", "en"))

    def test_start_then_confirm_flow(self):
        sent = []

        def fake_send(chat_id, text, confirm=False, speak=True):
            sent.append((chat_id, text, confirm))

        start_resp = {
            "draft_id": "draft-1",
            "stream_token": "token-1",
            "status": "AWAITING_CONFIRM",
            "detected_language": "en",
            "citizen_message": "Please confirm this pothole complaint.",
            "questions": ["Please confirm this pothole complaint."],
            "missing_required_fields": [],
            "draft_card": {
                "category_label": "Roads",
                "broad_location_taluka": "Nanded",
                "scrubbed_summary": "Pothole near station",
            },
        }
        confirm_resp = {"grievance_id": "GRV-2026-000111", "receipt_token": "receipt-1"}

        bot.SESSIONS.clear()
        with patch.object(bot, "send_message", side_effect=fake_send), patch.object(
            bot, "nivaran_start", return_value=start_resp
        ), patch.object(bot, "nivaran_confirm", return_value=confirm_resp):
            bot.handle_text(11, "Pothole near Nanded railway station", "m1")
            bot.handle_text(11, "yes", "m2")

        self.assertTrue(sent[0][2])
        self.assertIn("Please confirm this pothole complaint.", sent[0][1])
        self.assertIn("GRV-2026-000111", sent[1][1])
        self.assertEqual(bot.SESSIONS[11]["status"], "submitted")


if __name__ == "__main__":
    unittest.main()
