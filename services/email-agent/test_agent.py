import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch

import agent

OWNER = "owner@gmail.com"
INTAKE = "owner+nivaran@gmail.com"
CITIZEN = "asha@example.com"
PASS = "mx.google.com; dkim=pass header.i=@example.com; dmarc=pass (p=NONE) header.from=example.com"
JPEG = b"\xff\xd8\xff" + b"0" * 30000


def make(text="", sender="Asha Patil <asha@example.com>", to=INTAKE, subject="Garbage", photo=None, auth=PASS, **extra):
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = extra.pop("mid", "<m1@example.com>")
    if auth:
        msg["Authentication-Results"] = auth
    for name, value in extra.items():
        msg[name.replace("_", "-")] = value
    msg.set_content(text)
    if photo:
        msg.add_attachment(photo, maintype="image", subtype="jpeg", filename="p.jpg")
    return msg


def resp(status="NEEDS_INFO", message="Which taluka is it in?", actions=(), lang="en", **extra):
    return {
        "draft_id": "d1", "stream_token": "tok", "status": status, "citizen_message": message,
        "detected_language": lang, "missing_required_fields": [], "attachments": [], "draft_card": {},
        "ui_actions": [{"type": a} for a in actions], **extra,
    }


CARD = {"category_label": "Garbage", "broad_location_taluka": "Nanded",
        "broad_location_locality": "Bus stand, Nanded", "scrubbed_summary": "Garbage near the bus stand."}
READY = resp("AWAITING_CONFIRM", "Tap Confirm.", draft_card=CARD)


class FakeApi:
    def __init__(self, **answers):
        self.answers = answers
        self.calls = []

    def __getattr__(self, name):
        def call(*args):
            self.calls.append((name,) + args)
            answer = self.answers.get(name)
            if isinstance(answer, list):
                answer = answer.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        return call

    def names(self):
        return [c[0] for c in self.calls]


class FakeBox:
    uidvalidity = 7

    def __init__(self, messages=()):
        self.messages = dict(messages)
        self.read_uids = []

    def newest_uid(self):
        return max(self.messages or [0])

    def uids_after(self, last):
        return [u for u in sorted(self.messages) if u > last]

    def thread_uids(self, thread_id):
        return sorted(self.messages)

    def intake_uids(self, uids):
        return [u for u in uids if agent.is_for_intake(self.messages[u])]

    def read(self, uid):
        self.read_uids.append(uid)
        return uid, "t1", self.messages[uid]


class AgentTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = agent.State(Path(folder.name) / "state.json")
        self.sent = []
        for name, value in (("EMAIL_ADDRESS", OWNER), ("INTAKE_ADDRESS", INTAKE)):
            patcher = patch.object(agent, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        agent.log.disabled = True

    def start(self, api, box=None):
        bot = agent.Agent(state=self.state, api=api, send=self.sent.append)
        box = box or FakeBox()
        bot.poll(box)
        return bot, box

    def deliver(self, bot, box, *messages):
        for msg in messages:
            box.messages[max(box.messages or [0]) + 1] = msg
            bot.poll(box)

    def body(self, index=-1):
        return self.sent[index].get_content()

    # Reading an email

    def test_quoted_text_and_signature_are_removed(self):
        for tail in (
            "On Tue, 29 Dec 2026 at 7:17 PM, Nivaran AI <a@b.com> wrote:\n> Which taluka?",
            "On Tue, 29 Dec 2026 at 7:17 PM, Nivaran AI\n<a@b.com> wrote:\n> Which taluka?",
            "मंगल, 29 दिस॰ 2026 को 7:17 pm बजे Nivaran AI <a@b.com> ने लिखा:\n> तालुका?",
            "--\nAsha Patil\n9999999999",
            "-----Original Message-----\nWhich taluka?",
            "Sent from my iPhone",
        ):
            self.assertEqual(agent.strip_quoted("Nanded, near bus stand\n\n" + tail), "Nanded, near bus stand")

    def test_reply_written_below_the_quote_is_kept(self):
        text = "On Tue, 29 Dec 2026, Nivaran wrote:\n> Which taluka?\n\nNanded"
        self.assertEqual(agent.strip_quoted(text), "Nanded")

    def test_html_email_keeps_only_the_new_text(self):
        source = "<div>Broken pipe<br>near school</div><div class='gmail_quote'>On x wrote:<blockquote>old</blockquote></div>"
        self.assertEqual(agent.strip_quoted(agent.html_to_text(source)), "Broken pipe\nnear school")

    def test_yes_needs_a_clear_yes(self):
        for text in ("YES", "Yes.", "हाँ", "हो", "Yes\n\nThanks,\nAsha", "Yes\nAsha Patil"):
            self.assertTrue(agent.Mail(make(text)).is_yes, text)
        for text in ("Yes\nbut the place is wrong", "yes but wrong taluka", "No", "", "Yes\nRamesh"):
            self.assertFalse(agent.Mail(make(text)).is_yes, text)

    def test_map_links(self):
        self.assertEqual(agent.take_pin("See https://www.google.com/maps?q=19.1383,77.3210.")[1], (19.1383, 77.3210))
        text, pin, _ = agent.take_pin("here https://maps.app.goo.gl/abc",
                                      expand=lambda url: "https://www.google.com/maps/place/x/@1.5,2.5,17z/data=!3d19.13!4d77.32")
        self.assertEqual((text, pin), ("here", (19.13, 77.32)))
        self.assertEqual(agent.take_pin("https://evil.com/maps?q=19.1,77.3")[1:], (None, False))
        self.assertEqual(agent.expand_map_link("https://evil.com/x"), "")

    # Who gets an answer

    def test_personal_mail_is_never_opened(self):
        api = FakeApi()
        bot, box = self.start(api)
        self.deliver(bot, box, make("Dinner tonight?", to=OWNER))
        self.assertEqual((box.read_uids, self.sent, api.calls), ([], [], []))

    def test_mail_from_before_the_first_run_is_left_alone(self):
        api = FakeApi()
        bot, box = self.start(api, FakeBox({1: make("Old complaint about garbage")}))
        bot.poll(box)
        self.assertEqual((box.read_uids, self.sent), ([], []))

    def test_automatic_and_unverified_mail_gets_no_answer(self):
        api = FakeApi()
        bot, box = self.start(api)
        self.deliver(
            bot, box,
            make("Out of office today", Auto_Submitted="auto-replied"),
            make("Big sale on now", List_Unsubscribe="<x>"),
            make("Delivery failed badly", sender="mailer-daemon@example.com"),
            make("Our own reply text", sender=OWNER),
            make("Garbage is piling up", auth=None),
            make("Garbage is piling up", auth="mx.google.com; dmarc=fail header.from=example.com"),
            make("Garbage is piling up", auth="evil.com; dmarc=pass header.from=example.com"),
            make("Garbage is piling up", auth="mx.google.com; dmarc=pass header.from=evil.com"),
        )
        self.assertEqual((self.sent, api.calls), ([], []))
        self.assertEqual(self.state.pending, {})

    def test_replies_to_one_sender_are_limited(self):
        bot, box = self.start(FakeApi())
        with patch.object(agent, "MAX_REPLIES_PER_DAY", 2):
            self.deliver(bot, box, *[make("Hi", subject="Hi") for _ in range(4)])
        self.assertEqual(len(self.sent), 2)

    # The conversation

    def test_missing_location_is_asked_in_the_same_thread_then_submitted(self):
        api = FakeApi(
            start=resp(actions=["REQUEST_LOCATION"]), reply=resp(actions=["REQUEST_IMAGES"]),
            photos_step=READY, confirm={"grievance_id": "GRV-2026-000123", "receipt_token": "secret"},
        )
        bot, box = self.start(api)
        self.deliver(bot, box, make("Garbage is piling up outside my house"))
        first = self.sent[0]
        self.assertEqual(first["To"], CITIZEN)
        self.assertEqual(first["Reply-To"], INTAKE)
        self.assertEqual(first["In-Reply-To"], "<m1@example.com>")
        self.assertEqual(first["Auto-Submitted"], "auto-replied")
        self.assertIn("Which taluka is it in?", self.body())
        self.assertIn("Google Maps", self.body())

        self.deliver(bot, box, make("Nanded, near the bus stand", mid="<m2@example.com>"))
        self.assertIn(("photos_step", "skip"), [(c[0], c[-1]) for c in api.calls])
        self.assertIn("Reply YES", self.body())
        self.assertIn("Place: Bus stand, Nanded\n", self.body())
        self.assertNotIn("confirm", api.names())

        self.deliver(bot, box, make("Yes", mid="<m3@example.com>"))
        self.assertIn("GRV-2026-000123", self.body())
        self.assertNotIn("secret", self.body())

    def test_a_longer_approval_submitted_by_the_api_is_recorded(self):
        api = FakeApi(start=READY, upload=READY, status={"status": "SUBMITTED"},
                      reply=resp("SUBMITTED", receipt={"grievance_id": "GRV-2026-000124", "receipt_token": "secret"}))
        bot, box = self.start(api)
        self.deliver(bot, box, make("Garbage near Nanded bus stand"), make("Please submit it", photo=JPEG))
        self.assertEqual(api.names(), ["start", "upload", "reply"])
        self.assertIn("GRV-2026-000124", self.body())
        self.assertNotIn("secret", self.body())
        self.deliver(bot, box, make("Thank you so much"))
        self.assertEqual(api.names()[3:], ["status"])

    def test_a_message_after_submitting_does_not_file_again(self):
        self.state.submitted[agent.short_hash("t1", CITIZEN)] = "GRV-2026-000123"
        api = FakeApi(status={"status": "IN_REVIEW"})
        bot, box = self.start(api)
        self.deliver(bot, box, make("Thanks a lot for the help"))
        self.assertEqual(api.names(), ["status"])
        self.assertIn("IN REVIEW", self.body())

    def test_yes_after_a_restart_shows_the_summary_again(self):
        api = FakeApi(start=READY)
        bot, box = self.start(api)
        box.messages[1] = make("Garbage near Nanded bus stand")
        self.state.last_uid = 1
        self.deliver(bot, box, make("Yes"))
        self.assertEqual(api.names(), ["start"])
        self.assertIn("Garbage near Nanded bus stand", api.calls[0][1])
        self.assertIn("Reply YES", self.body())

    def test_an_expired_draft_is_rebuilt_from_the_thread(self):
        api = FakeApi(start=[resp(), READY], reply=agent.ApiError(409, "Draft is closed"))
        bot, box = self.start(api)
        self.deliver(bot, box, make("Garbage is piling up"), make("It is in Nanded, bus stand"))
        text = api.calls[-1][1]
        self.assertIn("Garbage is piling up", text)
        self.assertIn("It is in Nanded, bus stand", text)

    def test_photo_and_map_link_are_added(self):
        pinned = resp(actions=["REQUEST_LOCATION"], draft_card={"latitude": 19.1, "longitude": 77.3},
                      google_address_suggestion="Nala Rd")
        api = FakeApi(start=resp(), location=pinned, upload=pinned)
        bot, box = self.start(api)
        self.deliver(bot, box, make("Garbage here https://www.google.com/maps?q=19.1,77.3", photo=JPEG))
        self.assertEqual(api.names(), ["start", "location", "upload"])
        self.assertIn("map location", self.body())
        self.assertNotIn("Nala Rd", self.body())

    def test_a_rejected_photo_is_explained(self):
        api = FakeApi(start=READY, upload=agent.ApiError(422, "This photo does not show the problem."))
        bot, box = self.start(api)
        self.deliver(bot, box, make("Garbage near Nanded bus stand", photo=JPEG))
        self.assertIn("does not show the problem", self.body())
        self.assertIn("Reply YES", self.body())

    def test_replies_use_the_citizens_language(self):
        api = FakeApi(start=resp(message="ही समस्या कोणत्या तालुक्यात आहे?", actions=["REQUEST_LOCATION"], lang="mr"))
        bot, box = self.start(api)
        self.deliver(bot, box, make("माझ्या घरासमोर कचरा पडला आहे", subject="तक्रार"))
        self.assertIn("जवळची खूण", self.body())
        self.assertIn("उत्तर द्या", self.body())

    # Failures

    def test_api_failure_is_retried_later(self):
        api = FakeApi(start=[agent.ApiError(503), resp()])
        bot, box = self.start(api)
        self.deliver(bot, box, make("Garbage is piling up"))
        self.assertEqual(self.sent, [])
        bot.poll(box)
        self.assertEqual(api.names(), ["start"])
        self.state.pending[1]["next"] = 0
        bot.poll(box)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.state.pending, {})

    def test_a_failed_send_does_not_repeat_the_api_turn(self):
        api = FakeApi(start=resp())
        bot, box = self.start(api)
        bot.send = lambda msg: (_ for _ in ()).throw(agent.smtplib.SMTPServerDisconnected("x"))
        self.deliver(bot, box, make("Garbage is piling up"))
        bot.send = self.sent.append
        self.state.pending[1]["next"] = 0
        bot.poll(box)
        self.assertEqual(api.names(), ["start"])
        self.assertEqual(len(self.sent), 1)

    def test_saved_state_has_no_personal_data(self):
        api = FakeApi(start=READY, confirm={"grievance_id": "GRV-2026-000123"})
        bot, box = self.start(api)
        self.deliver(bot, box, make("Garbage near Nanded bus stand"), make("Yes"))
        saved = self.state.path.read_text()
        for private in (CITIZEN, "Garbage", "tok", "d1"):
            self.assertNotIn('"{0}"'.format(private), saved)
            self.assertNotIn(CITIZEN, saved)
        self.assertEqual(list(agent.State(self.state.path).submitted.values()), ["GRV-2026-000123"])

    def test_same_mail_thread_keeps_different_senders_and_replies_separate(self):
        api = FakeApi(start=[resp(draft_id="draft-a", stream_token="token-a"),
                             resp(draft_id="draft-b", stream_token="token-b")], reply=resp())
        bot, box = self.start(api)
        self.deliver(bot, box, make("First water report", mid="<a1@example.com>", Reply_To="elsewhere@example.net"))
        self.deliver(bot, box, make("Second road report", sender="Bhavesh <bhavesh@example.com>", mid="<b1@example.com>"))
        self.deliver(bot, box, make("Nanded near the school", mid="<a2@example.com>"))
        self.assertEqual([mail["To"] for mail in self.sent], [CITIZEN, "bhavesh@example.com", CITIZEN])
        self.assertEqual([mail["In-Reply-To"] for mail in self.sent], ["<a1@example.com>", "<b1@example.com>", "<a2@example.com>"])
        self.assertEqual(len(bot.conversation.sessions), 2)
        replies = [call for call in api.calls if call[0] == "reply"]
        self.assertEqual(replies[0][1]["draft_id"], "draft-a")


class MailboxTest(unittest.TestCase):
    def test_fetch_reads_uid_and_thread(self):
        box = agent.Mailbox.__new__(agent.Mailbox)

        class Imap:
            def uid(self, *args):
                return "OK", [
                    (b"1 (X-GM-THRID 99 UID 5 BODY[] {20}", make("Hello").as_bytes()), b")",
                    (b"2 (X-GM-THRID 98 BODY[] {20}", make("Hi").as_bytes()), b" UID 6)",
                ]

        box.imap = Imap()
        self.assertEqual([row[:2] for row in box._fetch([5, 6], "BODY.PEEK[]")], [(5, "99"), (6, "98")])




if __name__ == "__main__":
    unittest.main()


def test_email_source_is_set_by_adapter(monkeypatch):
    api = agent.IntakeApi()
    sent = []
    monkeypatch.setattr(api, '_call', lambda method, path, data: sent.append(data) or {})
    api.start('Synthetic water report', 'en')
    assert sent[0]['channel'] == 'EMAIL'
