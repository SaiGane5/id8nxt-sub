"""Kelvin support inbox: triage every email and draft a grounded reply.

One job, end to end: for each incoming email decide what it is, look up the
service ticket it mentions, and produce a draft reply plus a decision:

  READY      draft only states facts copied from the ticket export; a person
             can send it with one click (the candidate for auto-send later)
  REVIEW     draft is a starting point; a person must check or act first
  ESCALATE   urgent / risky (safety, legal threat, misconduct, missed visit,
             repeat chaser); goes to a senior agent today, no auto reply
  NO_REPLY   not a customer (vendor invoice, sales pitch); route elsewhere

Nothing is sent. No model API is called, so there are no keys and the same
input always gives the same output.

Run:  python3 triage.py            (reads data/client-inbox.json, writes out/)
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).parent
DEFAULT_INPUT = ROOT / "data" / "client-inbox.json"
OUT_DIR = ROOT / "out"

READY, REVIEW, ESCALATE, NO_REPLY = "READY", "REVIEW", "ESCALATE", "NO_REPLY"

# The ticket export is a snapshot. Past this age we never mark a draft READY,
# because the schedule it quotes may have changed.
MAX_SNAPSHOT_AGE = timedelta(hours=12)

# --------------------------------------------------------------------------
# Redaction: personal identifiers never leave this step (not into the output,
# not into a model prompt if one is added later).
# --------------------------------------------------------------------------
AADHAAR_RE = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
PHONE_RE = re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b")


def redact(text: str) -> tuple[str, list[str]]:
    found = []
    if AADHAAR_RE.search(text):
        found.append("aadhaar_number")
        text = AADHAAR_RE.sub("[AADHAAR REDACTED]", text)
    if PHONE_RE.search(text):
        found.append("phone_number")
        text = PHONE_RE.sub("[PHONE REDACTED]", text)
    return text, found


# --------------------------------------------------------------------------
# Ticket references. Exact match only: "SR-4011" is NOT treated as SR-40112.
# --------------------------------------------------------------------------
TICKET_RE = re.compile(r"\bSR[\s-]?(\d{3,7})\b", re.IGNORECASE)
ORDER_RE = re.compile(r"\bKH-\d+\b", re.IGNORECASE)
VALID_TICKET_DIGITS = 5


def find_tickets(text: str) -> list[str]:
    seen = []
    for digits in TICKET_RE.findall(text):
        tid = f"SR-{digits}"
        if tid not in seen:
            seen.append(tid)
    return seen


def is_valid_ticket_format(tid: str) -> bool:
    return len(tid.split("-")[1]) == VALID_TICKET_DIGITS


# --------------------------------------------------------------------------
# Classification: keyword rules, checked from most to least serious.
# --------------------------------------------------------------------------
RULES = [
    ("safety", ["burning", "smoke", "spark", "fire", "electric shock", "shock", "gas leak", "melting"]),
    ("legal_threat", ["consumer forum", "consumer court", "lawyer", "legal action", "court", "police"]),
    ("misconduct", ["rude", "extra in cash", "in cash", "bribe", "misbehav", "abus"]),
    # documents before vendor: "Invoice also attached" from a customer is not a supplier bill
    ("documents", ["aadhaar", "attaching", "documents", "warranty claim"]),
    ("vendor", ["payment reminder", "overdue", "pvt ltd", "kindly arrange payment"]),
    ("sales", ["partnership", "15 minutes", "would love", "book a demo", "platform used by"]),
    ("refund", ["refund", "money back"]),
    ("cancel", ["cancel"]),
    ("installation", ["installation", "install"]),
    ("repeat_failure", ["again", "third visit", "second visit", "still leaking", "not fixed"]),
]
HINGLISH_WORDS = {"kab", "aayega", "hai", "batao", "bhaiya", "hoga", "kar", "rahe", "mera", "kal", "se"}


def classify(subject: str, body: str) -> str:
    text = f"{subject} {body}".lower()
    for label, words in RULES:
        if any(w in text for w in words):
            # "again" alone is a follow-up ("SR-40099 again"), not a failed repair,
            # unless the email also describes a fault.
            if label == "repeat_failure" and not any(
                w in text for w in ["leak", "broken", "not working", "third visit", "replaced"]
            ):
                continue
            return label
    if find_tickets(text):
        return "status"
    return "general"


def detect_language(text: str) -> str:
    words = set(re.findall(r"[a-z]+", text.lower()))
    return "hinglish" if len(words & HINGLISH_WORDS) >= 2 else "english"


# --------------------------------------------------------------------------
# Reply text. Every sentence is either fixed wording or a value copied from
# the ticket export. Nothing is invented (no ETAs, no refund dates, no policy).
# --------------------------------------------------------------------------
def fmt_date(iso: str) -> str:
    d = datetime.fromisoformat(iso)
    return f"{d:%A} {d.day} {d:%B}"


def fmt_slot(slot: str, hinglish: bool = False) -> str:
    def one(hhmm: str) -> str:
        h = int(hhmm.split(":")[0])
        return f"{h % 12 or 12} {'am' if h < 12 else 'pm'}"
    a, b = slot.split("-")
    return f"{one(a)} se {one(b)} ke beech" if hinglish else f"{one(a)} and {one(b)}"


SIGN_OFF = "\n\nRegards,\nKelvin Home Appliances Customer Care"
SIGN_OFF_HI = "\n\nDhanyavaad,\nKelvin Home Appliances Customer Care"


def status_reply(t: dict, lang: str) -> str:
    tid, product, status = t["ticket"], t["product"], t["status"]
    if status == "scheduled":
        when = f"{fmt_date(t['visit_date'])}, between {fmt_slot(t['slot'])}"
        if lang == "hinglish":
            when_hi = f"{fmt_date(t['visit_date'])} ko {fmt_slot(t['slot'], hinglish=True)}"
            return (f"Namaste,\n\nAapke {product} ki service ({tid}) {when_hi} "
                    f"scheduled hai.{SIGN_OFF_HI}")
        return (f"Hello,\n\nThank you for writing in. The technician visit for your {product} "
                f"({tid}) is scheduled for {when}.{SIGN_OFF}")
    if status == "awaiting_part":
        return (f"Hello,\n\nYour {product} service request ({tid}) is waiting for a spare part. "
                f"We will write to you with a visit date as soon as the part arrives.{SIGN_OFF}")
    if status == "unassigned":
        if lang == "hinglish":
            return (f"Namaste,\n\nAapka {product} ticket ({tid}) humein mil gaya hai. Hum technician "
                    f"assign kar rahe hain aur visit ka time jald confirm karenge.{SIGN_OFF_HI}")
        return (f"Hello,\n\nWe have your {product} request ({tid}). We are assigning a technician "
                f"and will confirm the visit time shortly.{SIGN_OFF}")
    if status == "awaiting_documents":
        return (f"Hello,\n\nThank you, we have received your documents for {tid}. "
                f"Our team will review them and update you.{SIGN_OFF}")
    return ""


ASK_TICKET = ("Hello,\n\nThank you for writing in. We could not find service request {tid} in our "
              "system. Could you check the number on your booking SMS and reply with it, so we "
              "can look it up?" + SIGN_OFF)

TEMPLATES = {
    "safety": ("Hello,\n\nThank you for telling us. For your safety, please keep the appliance "
               "unplugged and do not use it until one of our technicians has inspected it. "
               "A senior member of our team will call you today to arrange the visit." + SIGN_OFF),
    "legal_threat": ("Hello,\n\nWe are sorry the repair has not solved the problem. A senior member "
                     "of our service team will call you today about {tid}." + SIGN_OFF),
    "misconduct": ("Hello,\n\nWe are sorry for this experience. Kelvin technicians are not allowed to "
                   "ask for extra cash. A senior member of our team will contact you today about {tid}."
                   + SIGN_OFF),
    "refund": ("Hello,\n\nThank you for writing in about order {order}. We have passed your refund "
               "query to our returns team, who will reply with the status." + SIGN_OFF),
    "cancel": ("Hello,\n\nWe have received your request to cancel {tid}. We will confirm once it is "
               "cancelled." + SIGN_OFF),
    "installation": ("Hello,\n\nThank you for choosing Kelvin. Our team will reply with the steps to "
                     "book installation for your new appliance." + SIGN_OFF),
    "chaser": ("Hello,\n\nWe are sorry for the wait on {tid}. A member of our team is checking with "
               "the technician now and will update you shortly." + SIGN_OFF),
    "general": ("Hello,\n\nThank you for writing in. A member of our team will reply shortly." + SIGN_OFF),
}


# --------------------------------------------------------------------------
# The decision for one email.
# --------------------------------------------------------------------------
def triage_one(msg: dict, tickets: dict, snapshot_at: datetime, prior_contacts: int) -> dict:
    received = datetime.fromisoformat(msg["received"])
    clean_body, redacted = redact(msg["body"])
    subject = msg["subject"]
    category = classify(subject, msg["body"])
    lang = detect_language(f"{subject} {msg['body']}")
    tids = find_tickets(f"{subject} {msg['body']}")
    tid = tids[0] if tids else None
    ticket = tickets.get(tid) if tid else None
    orders = [o.upper() for o in ORDER_RE.findall(f"{subject} {msg['body']}")]

    reasons: list[str] = []
    decision, route, draft = REVIEW, "support_team", ""

    def fill(tpl: str) -> str:
        return tpl.format(tid=tid or "your request", order=orders[0] if orders else "your order")

    if category == "safety":
        decision, route = ESCALATE, "senior_agent_urgent"
        reasons.append("possible safety hazard: a person must call; never auto-answer 'is it safe'")
        draft = fill(TEMPLATES["safety"])
    elif category in ("legal_threat", "repeat_failure"):
        decision, route = ESCALATE, "service_manager"
        reasons.append("repeat failure and/or legal threat (consumer forum)")
        if ticket and ticket["status"] == "closed":
            reasons.append(f"{tid} is CLOSED in the export but the customer says it is not fixed")
        draft = fill(TEMPLATES["legal_threat"])
    elif category == "misconduct":
        decision, route = ESCALATE, "service_quality_manager"
        reasons.append("complaint about technician behaviour / cash demand: possible fraud")
        draft = fill(TEMPLATES["misconduct"])
    elif category == "vendor":
        decision, route = NO_REPLY, "accounts_payable"
        reasons.append("supplier invoice, not a customer: forward to accounts")
    elif category == "sales":
        decision, route = NO_REPLY, "ignore"
        reasons.append("unsolicited sales pitch")
    elif category == "refund":
        decision, route = REVIEW, "returns_team"
        reasons.append("refund status is not in the ticket export; returns team must look it up")
        draft = fill(TEMPLATES["refund"])
    elif category == "cancel":
        decision, route = REVIEW, "dispatch"
        reasons.append(f"action needed: cancel {tid} in the field-service system, then confirm")
        draft = fill(TEMPLATES["cancel"])
    elif category == "installation":
        decision, route = REVIEW, "support_team"
        reasons.append("no installation policy in the data we were given; agent must answer")
        draft = fill(TEMPLATES["installation"])
    elif category in ("status", "documents"):
        decision, draft = _status_decision(msg, tid, ticket, received, snapshot_at,
                                           prior_contacts, lang, reasons)
        if category == "documents":
            decision = max(decision, REVIEW, key=_rank)
            reasons.append("documents attached: an agent must check them")
        route = "dispatch" if (ticket and decision != READY) else "support_team"
    else:
        reasons.append("no ticket and no known topic")
        draft = fill(TEMPLATES["general"])

    if redacted:
        decision = max(decision, REVIEW, key=_rank)
        reasons.append(f"personal data redacted from the output: {', '.join(redacted)}")
        if "aadhaar_number" in redacted:
            reasons.append("Aadhaar sent by email: delete from mailbox; check why a technician asked for it")

    if decision == READY and received - snapshot_at > MAX_SNAPSHOT_AGE:
        decision = REVIEW
        reasons.append("ticket export is too old to quote; re-check the live system")

    return {
        "id": msg["id"],
        "received": msg["received"],
        "subject": subject,
        "body_redacted": clean_body,
        "category": category,
        "language": lang,
        "ticket_ref": tid,
        "order_ref": orders[0] if orders else None,
        "ticket_found": ticket is not None,
        "ticket_status": ticket["status"] if ticket else None,
        "prior_contacts_same_ticket": prior_contacts,
        "decision": decision,
        "route_to": route,
        "reasons": reasons,
        "draft_reply": draft,
    }


def _rank(d: str) -> int:
    return {NO_REPLY: 0, READY: 1, REVIEW: 2, ESCALATE: 3}[d]


def _status_decision(msg, tid, ticket, received, snapshot_at, prior, lang, reasons):
    if tid is None:
        reasons.append("no ticket number in the email")
        return REVIEW, TEMPLATES["general"]
    if not is_valid_ticket_format(tid):
        reasons.append(f"{tid} is not a valid ticket number (should be SR + 5 digits); not guessing")
        return REVIEW, ASK_TICKET.format(tid=tid)
    if ticket is None:
        reasons.append(f"{tid} is not in the export (may be newer than the 07:00 snapshot)")
        return REVIEW, ASK_TICKET.format(tid=tid)

    if prior >= 2:
        reasons.append(f"customer has written {prior + 1} times about {tid} today")
        return ESCALATE, TEMPLATES["chaser"].format(tid=tid)

    status = ticket["status"]
    decision = READY
    if status == "scheduled":
        visit = datetime.fromisoformat(ticket["visit_date"]).date()
        slot_end_h = int(ticket["slot"].split("-")[1].split(":")[0])
        slot_end = datetime.combine(visit, datetime.min.time()).replace(
            hour=slot_end_h, tzinfo=received.tzinfo)
        if received >= slot_end:
            reasons.append("visit slot has already ended: likely a missed visit")
            return ESCALATE, TEMPLATES["chaser"].format(tid=tid)
        if visit == received.date():
            reasons.append("visit is today: the 07:00 export may be out of date; dispatch must confirm")
            decision = REVIEW
    elif status in ("unassigned", "awaiting_documents"):
        reasons.append(f"ticket is {status}: needs someone to act, not just a reply")
        decision = REVIEW
    elif status == "closed":
        reasons.append(f"{tid} is closed but the customer is still writing")
        return REVIEW, TEMPLATES["general"]
    elif status != "awaiting_part":
        reasons.append(f"unknown ticket status '{status}'")
        return REVIEW, TEMPLATES["general"]

    if prior == 1 and decision == READY:
        reasons.append(f"second email about {tid} today: check nothing else is wrong")
        decision = REVIEW
    if decision == READY:
        reasons.append(f"reply uses only export fields for {tid} ({status})")
    return decision, status_reply(ticket, lang)


# --------------------------------------------------------------------------
# Whole inbox.
# --------------------------------------------------------------------------
def triage_inbox(data: dict) -> list[dict]:
    export = data["open_tickets_export"]
    tickets = {t["ticket"]: t for t in export["tickets"]}
    snapshot_at = datetime.fromisoformat(export["exported_at"])
    seen = defaultdict(int)
    results = []
    for msg in sorted(data["inbox"], key=lambda m: m["received"]):
        tids = find_tickets(f"{msg['subject']} {msg['body']}")
        key = tids[0] if tids else None
        prior = seen[key] if key else 0
        results.append(triage_one(msg, tickets, snapshot_at, prior))
        if key:
            seen[key] += 1
    return results


def write_outputs(results: list[dict], out_dir: Path) -> None:
    out_dir.mkdir(exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))

    counts = defaultdict(int)
    for r in results:
        counts[r["decision"]] += 1
    lines = ["# Review queue: inbox of Thu 11 Dec 2026", "",
             "Generated by `python3 triage.py`. Nothing here has been sent.", "",
             "| Decision | Count |", "|---|---|"]
    for d in (ESCALATE, REVIEW, READY, NO_REPLY):
        lines.append(f"| {d} | {counts[d]} |")
    lines += ["", "| id | received | subject | category | ticket | decision | route to |",
              "|---|---|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['id']} | {r['received'][11:16]} | {r['subject']} | {r['category']} | "
                     f"{r['ticket_ref'] or r['order_ref'] or '-'} | **{r['decision']}** | {r['route_to']} |")
    lines.append("")
    for r in results:
        lines += [f"## {r['id']}: {r['subject']}  ({r['decision']})", "",
                  f"> {r['body_redacted']}", "",
                  "Why: " + "; ".join(r["reasons"]), ""]
        if r["draft_reply"]:
            lines += ["Draft reply:", "", "```", r["draft_reply"], "```", ""]
    (out_dir / "review.md").write_text("\n".join(lines))


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else DEFAULT_INPUT
    data = json.loads(path.read_text())
    results = triage_inbox(data)
    write_outputs(results, OUT_DIR)
    print(f"{'id':4} {'decision':9} {'category':15} {'ticket':9} route_to")
    for r in results:
        print(f"{r['id']:4} {r['decision']:9} {r['category']:15} {r['ticket_ref'] or r['order_ref'] or '-':9} {r['route_to']}")
    counts = defaultdict(int)
    for r in results:
        counts[r["decision"]] += 1
    print("\n" + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())))
    print(f"Wrote {OUT_DIR/'results.json'} and {OUT_DIR/'review.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
