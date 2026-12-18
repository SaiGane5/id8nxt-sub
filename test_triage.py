"""Tests for the parts we least want to get wrong.

The worst failure is not a clumsy reply. It is a confident, wrong reply sent
with no person in the loop: telling someone a burning microwave is fine,
quoting the wrong customer's visit, or copying an Aadhaar number around.

Run:  python3 -m unittest -v
"""

import copy
import json
import unittest
from pathlib import Path

import triage
from triage import ESCALATE, NO_REPLY, READY, REVIEW

DATA = json.loads((Path(__file__).parent / "data" / "client-inbox.json").read_text())


def run(data=DATA):
    return {r["id"]: r for r in triage.triage_inbox(data)}


def with_messages(*msgs):
    data = copy.deepcopy(DATA)
    data["inbox"] = list(msgs)
    return data


# What a careful support lead would decide for each of the 24 sample emails.
# If a rule change moves any of these, the test says which one.
EXPECTED = {
    "m01": REVIEW,    # visit is today; 07:00 export may be stale
    "m02": REVIEW,    # refund: no refund data
    "m03": ESCALATE,  # third repair, consumer-forum threat, ticket wrongly closed
    "m04": REVIEW,    # ticket unassigned: dispatch must act
    "m05": READY,
    "m06": NO_REPLY,  # supplier invoice
    "m07": REVIEW,    # second chaser, same-day visit
    "m08": REVIEW,    # Aadhaar in email
    "m09": READY,
    "m10": READY,     # awaiting part: factual, no ETA promised
    "m11": ESCALATE,  # burning smell
    "m12": READY,
    "m13": REVIEW,    # cancellation is an action, not a reply
    "m14": REVIEW,    # SR-4011 is malformed
    "m15": ESCALATE,  # third email, slot almost over
    "m16": NO_REPLY,  # sales pitch
    "m17": READY,
    "m18": REVIEW,
    "m19": READY,
    "m20": ESCALATE,  # technician demanded cash
    "m21": REVIEW,    # SR-40160 not in export
    "m22": REVIEW,    # second email about SR-40099
    "m23": REVIEW,
    "m24": READY,     # Hinglish, "sr 40133"
}


class EveryMessageHandled(unittest.TestCase):
    def test_all_24_get_exactly_the_expected_decision(self):
        results = run()
        self.assertEqual(set(results), set(EXPECTED))
        wrong = {k: (results[k]["decision"], v) for k, v in EXPECTED.items()
                 if results[k]["decision"] != v}
        self.assertEqual(wrong, {}, "id: (got, expected)")


class NeverAutoAnswerRiskyMail(unittest.TestCase):
    def test_safety_mail_is_escalated_and_never_says_safe(self):
        r = run()["m11"]
        self.assertEqual(r["decision"], ESCALATE)
        self.assertNotIn("safe to use", r["draft_reply"].lower())
        self.assertIn("unplugged", r["draft_reply"])

    def test_other_hazard_words_escalate_even_with_a_valid_ticket(self):
        msg = {"id": "x1", "received": "2026-12-11T09:00:00+05:30",
               "subject": "Status", "body": "SR-40087 status? Also the AC gave a spark and smoke."}
        r = run(with_messages(msg))["x1"]
        self.assertEqual(r["decision"], ESCALATE)

    def test_legal_threat_and_misconduct_escalate(self):
        results = run()
        self.assertEqual(results["m03"]["decision"], ESCALATE)
        self.assertEqual(results["m20"]["decision"], ESCALATE)

    def test_only_status_lookups_can_be_ready(self):
        for r in run().values():
            if r["decision"] == READY:
                self.assertEqual(r["category"], "status", r["id"])


class TicketMatchingIsExact(unittest.TestCase):
    def test_short_ticket_is_not_guessed(self):
        r = run()["m14"]
        self.assertEqual(r["ticket_ref"], "SR-4011")
        self.assertFalse(r["ticket_found"])
        self.assertNotEqual(r["decision"], READY)
        # must not leak another customer's schedule
        for other in ("SR-40112", "SR-40118", "December"):
            self.assertNotIn(other, r["draft_reply"])

    def test_loose_formats_parse(self):
        self.assertEqual(triage.find_tickets("sr 40133 kab hoga"), ["SR-40133"])
        self.assertEqual(triage.find_tickets("Ticket SR-40112."), ["SR-40112"])

    def test_ready_drafts_quote_the_export_exactly(self):
        tickets = {t["ticket"]: t for t in DATA["open_tickets_export"]["tickets"]}
        for r in run().values():
            if r["decision"] != READY:
                continue
            t = tickets[r["ticket_ref"]]
            self.assertIn(r["ticket_ref"], r["draft_reply"])
            if t["status"] == "scheduled":
                self.assertIn(triage.fmt_date(t["visit_date"]), r["draft_reply"], r["id"])


class PersonalDataIsRedacted(unittest.TestCase):
    def test_aadhaar_never_appears_in_output(self):
        dumped = json.dumps(list(run().values()))
        self.assertNotIn("4521 8890 1234", dumped)
        self.assertNotIn("452188901234", dumped)

    def test_phone_never_appears_in_output(self):
        dumped = json.dumps(list(run().values()))
        self.assertNotIn("90000 11223", dumped)


class StaleDataIsNotQuoted(unittest.TestCase):
    def test_old_export_blocks_ready(self):
        data = copy.deepcopy(DATA)
        data["open_tickets_export"]["exported_at"] = "2026-12-09T07:00:00+05:30"
        self.assertNotIn(READY, {r["decision"] for r in run(data).values()})

    def test_missed_slot_escalates(self):
        msg = {"id": "x2", "received": "2026-12-12T18:00:00+05:30",
               "subject": "Status", "body": "SR-40087 nobody came"}
        data = with_messages(msg)
        data["open_tickets_export"]["exported_at"] = "2026-12-12T07:00:00+05:30"
        self.assertEqual(run(data)["x2"]["decision"], ESCALATE)


if __name__ == "__main__":
    unittest.main()
