"""Email approval: only a reply sent from the owner's own account, to our exact request,
for the same clip version, approves; a re-render makes the old reply worthless."""
import email.utils
import os
import sys
import unittest
from email.message import EmailMessage
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.test_pipeline import Base  # noqa: E402
from studio import mailer, publisher as pub  # noqa: E402

OUTBOX = []
SENT = []   # what the owner's Sent folder holds


class FakeSMTP:
    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def login(self, *a): pass
    def send_message(self, m): OUTBOX.append(m)


class FakeIMAP:
    def __init__(self, *a, **k): pass
    def login(self, *a): pass
    def list(self): return "OK", [b'(\\HasNoChildren \\Sent) "/" "[Gmail]/Sent Mail"']
    def select(self, *a, **k): return "OK", [b"1"]
    def search(self, _c, *crit):   # SINCE <date>: everything in the fake Sent folder
        return "OK", [b" ".join(str(i + 1).encode() for i in range(len(SENT)))]
    def fetch(self, num, _what): return "OK", [(None, SENT[int(num) - 1].as_bytes())]
    def logout(self): pass


def reply(to_msg, text, frm="karoonaiagent3@gmail.com"):
    m = EmailMessage()
    m["From"] = frm; m["To"] = "karoonaiagent3@gmail.com"; m["Subject"] = "Re: " + to_msg["Subject"]
    m["In-Reply-To"] = to_msg["Message-ID"]; m["Message-ID"] = email.utils.make_msgid()
    m.set_content(text + "\n\nOn Sat, Dec 5 Brand Chapter One Studio wrote:\n> อนุมัติ → ระบบตั้งเวลาลง")
    return m


class MailTests(Base):
    def setUp(self):
        super().setUp()
        OUTBOX.clear(); SENT.clear()
        os.environ["GMAIL_APP_PASSWORD"] = "x"
        mailer.smtplib.SMTP_SSL = FakeSMTP
        mailer.imaplib.IMAP4_SSL = FakeIMAP
        cfg = mailer.CFG
        for p in cfg["platforms"].values():
            p["enabled"] = True
        pub.json_cfg_override = cfg

    def test_decide(self):
        self.assertEqual(mailer.decide("อนุมัติครับ")[0], "approve")
        self.assertEqual(mailer.decide("ไม่อนุมัติ ปกยังไม่สวย")[0], "reject")
        self.assertEqual(mailer.decide("ยกเลิก")[0], "cancel")
        self.assertIsNone(mailer.decide("ขอดูก่อน")[0])

    def test_quoted_text_does_not_approve(self):
        t = self.ready_ticket()
        mailer.request_approvals()
        SENT.append(reply(OUTBOX[0], "ขอดูก่อนนะ"))   # the quote contains "อนุมัติ" but the owner didn't say it
        mailer.check_replies()
        t = type(t).load(t.id)
        self.assertIsNone(t.latest_verdict("owner_approval"))

    def test_one_request_per_version(self):
        self.ready_ticket()
        mailer.request_approvals(); mailer.request_approvals()
        self.assertEqual(len(OUTBOX), 1)

    def test_reply_from_other_address_ignored(self):
        t = self.ready_ticket()
        mailer.request_approvals()
        SENT.append(reply(OUTBOX[0], "อนุมัติ", frm="someone@else.com"))
        mailer.check_replies()
        self.assertIsNone(type(t).load(t.id).latest_verdict("owner_approval"))

    def test_reply_from_second_owner_address_counts(self):
        t = self.ready_ticket()
        mailer.request_approvals()
        SENT.append(reply(OUTBOX[0], "อนุมัติ", frm="kakamayofficial@gmail.com"))
        mailer.check_replies()
        self.assertEqual(type(t).load(t.id).latest_verdict("owner_approval")["verdict"], "APPROVE")

    def test_approve_then_rerender_is_stale(self):
        t = self.ready_ticket()
        mailer.request_approvals()
        t = type(t).load(t.id)
        t.bump_version("render"); t.save()
        SENT.append(reply(OUTBOX[0], "อนุมัติ"))
        res = mailer.check_replies()
        self.assertEqual(res[0].get("ignored"), "stale version")
        self.assertIsNone(type(t).load(t.id).latest_verdict("owner_approval"))

    def test_approve_records_owner_verdict_and_publishes(self):
        t = self.ready_ticket()
        mailer.request_approvals()
        SENT.append(reply(OUTBOX[0], "อนุมัติ"))
        res = mailer.check_replies()
        self.assertTrue(res[0]["approved"])
        t = type(t).load(t.id)
        self.assertEqual(t.latest_verdict("owner_approval")["verdict"], "APPROVE")
        # a second run does not act on the same reply again
        self.assertEqual(mailer.check_replies(), [])


if __name__ == "__main__":
    unittest.main()


class ResendTests(MailTests):
    test_decide = test_quoted_text_does_not_approve = test_one_request_per_version = None
    test_reply_from_other_address_ignored = test_approve_then_rerender_is_stale = test_approve_records_owner_verdict_and_publishes = None
    def test_reply_to_first_copy_still_counts_after_resend(self):
        t = self.ready_ticket()
        mailer.request_approvals()
        first = OUTBOX[0]
        mailer.resend()
        self.assertEqual(len(OUTBOX), 2)
        SENT.append(reply(first, "อนุมัติ"))
        res = mailer.check_replies()
        self.assertTrue(res and res[0].get("approved"))
