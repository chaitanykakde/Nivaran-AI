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

        def fake_send(chat_id, text, confirm=False, speak=True, **kwargs):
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
        bot.PREFS.clear()
        with patch.object(bot, "send_message", side_effect=fake_send), patch.object(
            bot, "nivaran_chat", return_value=start_resp
        ), patch.object(bot, "nivaran_confirm", return_value=confirm_resp):
            bot.handle_text(11, "Pothole near Nanded railway station", "m1")
            bot.handle_text(11, "yes", "m2")

        self.assertTrue(sent[0][2])
        self.assertIn("Please confirm this pothole complaint.", sent[0][1])
        self.assertIn("GRV-2026-000111", sent[1][1])
        self.assertEqual(bot.SESSIONS[11]["status"], "submitted")

    def test_start_speaks_hindi_welcome_and_asks_to_talk(self):
        spoken = []
        sent = []

        def fake_voice(chat_id, text, lang=None):
            spoken.append((text, lang))

        def fake_telegram(method, payload=None, timeout=35):
            sent.append((method, payload or {}))
            return {}

        bot.SESSIONS.clear()
        bot.PREFS.clear()
        with patch.object(bot, "send_voice_reply", side_effect=fake_voice), patch.object(
            bot, "telegram", side_effect=fake_telegram
        ):
            bot.handle_text(21, "/start", "m-start")

        self.assertEqual(spoken[0][1], "hi")
        self.assertIn("निवारण", spoken[0][0])
        self.assertTrue(bot.PREFS[21]["voice_mode"])
        texts = [payload.get("text") for method, payload in sent if method == "sendMessage"]
        self.assertTrue(any("अब बोलें" in (text or "") for text in texts))

    def test_voice_note_is_transcribed_then_spoken_back(self):
        spoken = []
        sent = []

        def fake_voice(chat_id, text, lang=None):
            spoken.append((text, lang))

        def fake_telegram(method, payload=None, timeout=35):
            sent.append((method, payload or {}))
            return {"ok": True}

        reply = {
            "draft_id": "draft-mr",
            "stream_token": "token-mr",
            "status": "NEEDS_INFO",
            "detected_language": "mr",
            "citizen_message": "ही समस्या कोणत्या तालुक्यात आहे?",
            "questions": [],
            "missing_required_fields": ["broad_location_taluka"],
            "draft_card": {},
            "ui_actions": [],
        }
        bot.SESSIONS.clear()
        bot.PREFS.clear()
        bot.PROCESSED.clear()
        with patch.object(bot, "send_voice_reply", side_effect=fake_voice), patch.object(
            bot, "telegram", side_effect=fake_telegram
        ), patch.object(bot, "download_telegram_file", return_value=b"ogg"), patch.object(
            bot, "transcribe_audio", return_value=("माझ्या घरासमोर कचरा पडला आहे", "mr")
        ), patch.object(bot, "nivaran_chat", return_value=reply) as chat:
            bot.handle_update({
                "update_id": 9,
                "message": {
                    "message_id": 3,
                    "chat": {"id": 33},
                    "voice": {"file_id": "voice-1", "mime_type": "audio/ogg"},
                },
            })

        chat.assert_called_once()
        self.assertEqual(chat.call_args[0][0], "माझ्या घरासमोर कचरा पडला आहे")
        self.assertEqual(spoken[0], ("ही समस्या कोणत्या तालुक्यात आहे?", "mr"))
        self.assertTrue(bot.PREFS[33]["voice_mode"])
        texts = [payload.get("text") for method, payload in sent if method == "sendMessage"]
        self.assertIn("ही समस्या कोणत्या तालुक्यात आहे?", texts)
        self.assertTrue(any("आता बोला" in (text or "") for text in texts))

    def test_location_step_asks_for_a_telegram_pin(self):
        sent = []

        def fake_send(chat_id, text, confirm=False, speak=True, **kwargs):
            sent.append((text, kwargs))

        bot.SESSIONS.clear()
        bot.PREFS.clear()
        bot.PREFS[44] = {"language_code": "mr", "language_locked": True, "voice_mode": True}
        sess = {"draft_id": "draft-1", "stream_token": "token-1", "language_code": "mr", "status": "chatting"}
        bot.SESSIONS[44] = sess
        with patch.object(bot, "send_message", side_effect=fake_send):
            bot.advance(44, sess, {
                "status": "NEEDS_INFO",
                "detected_language": "mr",
                "citizen_message": "स्थान शेअर करा.",
                "ui_actions": [{"type": "REQUEST_LOCATION"}],
                "draft_card": {},
            })

        self.assertTrue(any((item[1].get("keyboard") or {}).get("keyboard") for item in sent))
        self.assertTrue(any("सध्याचे स्थान" in str(item[1].get("keyboard")) for item in sent))

    def test_reply_text_is_shown_before_the_voice_note(self):
        order = []

        def fake_voice(chat_id, text, lang=None):
            order.append("voice")

        def fake_telegram(method, payload=None, timeout=35):
            if method == "sendMessage":
                order.append("text")
            return {}

        bot.PREFS.clear()
        bot.PREFS[55] = {"language_code": "hi", "language_locked": True, "voice_mode": True}
        with patch.object(bot, "send_voice_reply", side_effect=fake_voice), patch.object(
            bot, "telegram", side_effect=fake_telegram
        ):
            bot.send_message(55, "कृपया तालुका बताएं।", speak_lang="hi")

        self.assertEqual(order, ["text", "voice"])

    def _advance(self, resp, voice_mode=False, **state):
        sent = []

        def fake_send(chat_id, text, confirm=False, speak=True, **kwargs):
            sent.append((text, kwargs))

        bot.SESSIONS.clear()
        bot.PREFS.clear()
        bot.PREFS[66] = {
            "language_code": "en", "language_locked": True,
            "voice_mode": voice_mode, "mic_hint_shown": True,
        }
        sess = {"draft_id": "d", "stream_token": "tok", "language_code": "en", "status": "chatting", **state}
        bot.SESSIONS[66] = sess
        base = {"status": "NEEDS_INFO", "detected_language": "en", "draft_card": {}}
        with patch.object(bot, "send_message", side_effect=fake_send), patch.object(
            bot, "send_voice_reply"
        ) as voice:
            bot.advance(66, sess, {**base, **resp})
        return sess, sent, voice

    def test_shared_pin_is_not_asked_for_again(self):
        sess, sent, voice = self._advance({
            "citizen_message": "Check the map suggestion below.",
            "google_address_suggestion": "Nala Rd, Vishnupuri",
            "ui_actions": [{"type": "REQUEST_LOCATION"}],
            "draft_card": {"broad_location_taluka": "Nanded", "latitude": 19.1, "longitude": 77.3},
        }, voice_mode=True)
        self.assertEqual(len(sent), 1)
        self.assertIn("Google Maps", sent[0][0])
        self.assertNotIn("keyboard", sent[0][1])
        self.assertNotIn("Nala Rd", str(sess))
        self.assertEqual(sent[0][1]["spoken"], bot.t("check_place", "en"))

    def test_shared_pin_hides_the_share_button_while_a_landmark_is_missing(self):
        for taluka, rows in (("", None), ("Nanded", 1)):
            _, sent, _ = self._advance({
                "citizen_message": "Which landmark is near?",
                "ui_actions": [{"type": "REQUEST_LOCATION"}],
                "draft_card": {"broad_location_taluka": taluka},
            }, pin_shared=True)
            self.assertEqual([item[0] for item in sent], ["Which landmark is near?"])
            keyboard = sent[0][1]["keyboard"]
            self.assertNotIn("request_location", str(keyboard))
            self.assertEqual(len(keyboard["keyboard"]) if keyboard else None, rows)

    def test_new_complaint_forgets_the_old_pin(self):
        bot.SESSIONS.clear()
        bot.SESSIONS[67] = {"draft_id": "old", "stream_token": "a", "pin_shared": True}
        sess = bot.remember_session(67, {"draft_id": "new", "stream_token": "b"}, "en")
        self.assertNotIn("pin_shared", sess)
        self.assertEqual(sess["stream_token"], "b")

    def test_location_button_is_removed_at_the_photo_step(self):
        bot.PREFS.clear()
        bot.PREFS[68] = {"language_code": "en", "language_locked": True, "voice_mode": True}
        keyboard = {"keyboard": [[{"text": "Share", "request_location": True}]]}
        with patch.object(bot, "telegram") as telegram, patch.object(
            bot, "DEEPGRAM_API_KEY", "test-key"
        ), patch.object(bot, "synthesize_speech", return_value=(b"OggS", "audio/ogg")), patch.object(
            bot, "telegram_upload"
        ) as upload:
            bot.send_message(68, "Where is it?", keyboard=keyboard)
            self.assertNotIn("reply_markup", upload.call_args[0][1])
            bot.send_message(68, "Any photos?", markup={"inline_keyboard": []})
            self.assertIn("remove_keyboard", upload.call_args[0][1]["reply_markup"])
            self.assertFalse(bot.PREFS[68]["keyboard_open"])
            # Without a voice note, the next plain message removes the button.
            bot.send_message(68, "Where is it?", speak=False, keyboard=keyboard)
            bot.send_message(68, "Noted.", speak=False)
            self.assertEqual(telegram.call_args[0][1]["reply_markup"], {"remove_keyboard": True})

    def test_location_request_is_one_message(self):
        for taluka, rows in (("", 1), ("Nanded", 2)):
            _, sent, _ = self._advance({
                "citizen_message": "Where is it?",
                "ui_actions": [{"type": "REQUEST_LOCATION"}],
                "draft_card": {"broad_location_taluka": taluka},
            })
            self.assertEqual(len(sent), 1)
            self.assertEqual(len(sent[0][1]["keyboard"]["keyboard"]), rows)

    def test_photo_request_is_one_message(self):
        for attachments, action in (([], "photo_skip"), ([{"id": "a"}], "photo_done")):
            _, sent, _ = self._advance({
                "citizen_message": "Any photos?",
                "ui_actions": [{"type": "REQUEST_IMAGES"}],
                "attachments": attachments,
            })
            self.assertEqual([item[0] for item in sent], ["Any photos?"])
            self.assertEqual(sent[0][1]["markup"]["inline_keyboard"][0][0]["callback_data"], action)

    def test_confirming_the_map_place_does_not_invent_a_landmark(self):
        bot.SESSIONS.clear()
        bot.PREFS.clear()
        bot.SESSIONS[77] = {
            "draft_id": "d", "stream_token": "tok", "map_suggestion": True, "suggest_taluka": "Nanded",
        }
        with patch.object(bot, "nivaran_edit", return_value={}) as edit, patch.object(bot, "advance"):
            bot.handle_callback(77, "loc_confirm", 1)
        self.assertEqual(
            edit.call_args[0][1],
            {"confirm_suggested_location": True, "broad_location_taluka": "Nanded"},
        )

    def test_unknown_location_keyboard_reply_requests_review(self):
        bot.SESSIONS.clear()
        bot.PREFS.clear()
        bot.SESSIONS[78] = {"draft_id": "d", "stream_token": "tok", "status": "chatting"}
        with patch.object(bot, "nivaran_location_review", return_value={}) as review, patch.object(
            bot, "advance"
        ), patch.object(bot, "nivaran_chat") as chat:
            bot.handle_text(78, bot.t("unknown_location", "mr"), "m1")
        review.assert_called_once()
        chat.assert_not_called()

    def test_video_message_explains_how_to_get_the_mic(self):
        bot.SESSIONS.clear()
        bot.PREFS.clear()
        bot.PROCESSED.clear()
        with patch.object(bot, "send_message") as send:
            bot.handle_update({"update_id": 1, "message": {
                "message_id": 1, "chat": {"id": 79}, "video_note": {"file_id": "v"},
            }})
        send.assert_called_once()
        self.assertEqual(send.call_args[0][1], bot.t("video_note", "hi"))

    def test_mic_hint_is_shown_once(self):
        bot.PREFS.clear()
        with patch.object(bot, "send_message") as send:
            bot.prompt_next_turn(80, "en")
            bot.prompt_next_turn(80, "en")
        send.assert_called_once()

    def test_typed_chat_is_spoken_without_start(self):
        bot.SESSIONS.clear()
        bot.PREFS.clear()
        with patch.object(bot, "send_voice_reply") as voice, patch.object(bot, "telegram"):
            bot.send_message(90, "Which taluka is it in?", speak_lang="en")
        voice.assert_called_once_with(90, "Which taluka is it in?", "en")

    def test_voice_falls_back_to_the_speech_api(self):
        with patch.object(bot, "DEEPGRAM_API_KEY", "test-key"), patch.object(
            bot, "synthesize_speech", side_effect=RuntimeError("down")
        ), patch.object(bot, "api_speech", return_value=(b"mp3", "audio/mpeg")), patch.object(
            bot, "telegram"
        ), patch.object(bot, "telegram_upload") as upload, patch.object(bot.log, "exception"):
            bot.send_voice_reply(91, "Hello", "en")
        self.assertEqual(upload.call_args[0][0], "sendAudio")


if __name__ == "__main__":
    unittest.main()


def test_telegram_source_is_set_by_adapter(monkeypatch):
    sent = []
    def request(method, path, **kwargs):
        sent.append(kwargs['payload'])
        return 200, {}
    monkeypatch.setattr(bot, 'nivaran_json', request)
    bot.nivaran_start('Synthetic water report', 'en', 'source-fixture')
    assert sent[0]['channel'] == 'TELEGRAM'


def test_reply_timeout_keeps_existing_draft_and_does_not_start_another(monkeypatch):
    chat=88001
    original={'draft_id':'existing-draft','stream_token':'private-token','status':'chatting','language_code':'en'}
    monkeypatch.setitem(bot.SESSIONS,chat,original)
    calls=[];sent=[]
    def unavailable(text,lang,message_id,sess=None):
        calls.append((message_id,sess))
        raise TimeoutError('private-token must not be logged')
    monkeypatch.setattr(bot,'nivaran_chat',unavailable)
    monkeypatch.setattr(bot,'send_message',lambda *args,**kwargs:sent.append(args))
    bot.handle_text(chat,'The leak is beside the school','stable-message')
    assert bot.SESSIONS[chat] is original
    assert calls==[('stable-message',original)] and sent


def test_initial_stream_failure_reuses_the_same_message_and_access_capability(monkeypatch,caplog):
    bodies=[]
    monkeypatch.setattr(bot,'api_bases',lambda:['https://example.invalid'])
    def stream(url,body,lang):
        bodies.append(dict(body))
        raise TimeoutError('private-provider-details')
    def fallback(method,path,**kwargs):
        bodies.append(dict(kwargs['payload']))
        return 200,{'draft_id':'same-draft','stream_token':kwargs['payload']['draft_access_token']}
    monkeypatch.setattr(bot,'_read_chat_stream',stream)
    monkeypatch.setattr(bot,'nivaran_json',fallback)
    result=bot.nivaran_chat('Synthetic water leak','en','stable-message')
    assert bodies[0]==bodies[1]
    assert bodies[0]['channel']=='TELEGRAM'
    assert len(bodies[0]['draft_access_token'])>=43
    assert result['stream_token']==bodies[0]['draft_access_token']
    assert 'private-provider-details' not in caplog.text


def test_upstream_failure_logs_neither_stream_token_nor_error_body(monkeypatch,caplog):
    monkeypatch.setattr(bot,'api_bases',lambda:['https://example.invalid'])
    monkeypatch.setattr(bot.time,'sleep',lambda *_:None)
    def unavailable(*args,**kwargs):raise OSError('private-token-from-url')
    monkeypatch.setattr(bot,'http_json',unavailable)
    import pytest
    with pytest.raises(bot.IntakeRequestError):
        bot.nivaran_json('POST','/reply?stream_token=private-token-from-url')
    assert 'private-token-from-url' not in caplog.text


def test_handler_never_sends_or_logs_raw_upstream_exception(monkeypatch,caplog):
    delivered=[]
    monkeypatch.setattr(bot,'PROCESSED',set())
    def failure(*args,**kwargs):
        raise RuntimeError('private-stream-token https://secret.invalid?key=provider-key')
    monkeypatch.setattr(bot,'handle_text',failure)
    monkeypatch.setattr(bot,'send_message',lambda *args,**kwargs:delivered.append(args))
    bot.handle_update({'update_id':991001,'message':{'message_id':1,'chat':{'id':991002},'text':'Synthetic service report'}})
    assert delivered
    assert 'private-stream-token' not in repr(delivered)+caplog.text
    assert 'provider-key' not in repr(delivered)+caplog.text
    assert 'RuntimeError' in caplog.text


def test_default_fallback_does_not_route_to_retained_pre_policy_api(monkeypatch):
    assert bot.DEFAULT_API_FALLBACK==''
    monkeypatch.setattr(bot,'NIVARAN_API','https://current.example')
    monkeypatch.setattr(bot,'NIVARAN_API_FALLBACK','')
    assert bot.api_bases()==['https://current.example']


def test_interleaved_chats_keep_drafts_capabilities_and_replies_in_their_own_session(monkeypatch):
    sessions={101:{'draft_id':'draft-a','stream_token':'token-a','status':'chatting','language_code':'en'},
              202:{'draft_id':'draft-b','stream_token':'token-b','status':'chatting','language_code':'en'}}
    monkeypatch.setattr(bot,'SESSIONS',sessions)
    seen=[];replies=[]
    def intake(text,language,message_id,sess=None):
        seen.append((message_id,sess['draft_id'],sess['stream_token']))
        return {'status':'NEEDS_INFO','citizen_message':'Please share the landmark.','draft_card':{},'questions':[], 'missing_required_fields':[]}
    monkeypatch.setattr(bot,'nivaran_chat',intake)
    monkeypatch.setattr(bot,'send_message',lambda chat_id,*args,**kwargs:replies.append(chat_id))
    for chat,text,message in [(101,'Near the first school','a1'),(202,'Near the second market','b1'),(101,'Beside the first school gate','a2')]:
        before=len(replies)
        bot.handle_text(chat,text,message)
        assert replies[before:] and set(replies[before:])=={chat}
    assert seen==[('a1','draft-a','token-a'),('b1','draft-b','token-b'),('a2','draft-a','token-a')]
