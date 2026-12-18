# Kelvin support inbox: triage + grounded draft replies

The client asked for AI that auto-replies to every support email by Monday. After reading their
24 sample emails, I built the first thing I'd actually put in front of their three agents: a
**triage queue with draft replies**. Every email gets a decision, a reason, a route and (where
appropriate) a draft. Only drafts made purely from ticket-system facts are marked `READY`.
Nothing is sent automatically.

- **Client note:** [CLIENT_NOTE.md](CLIENT_NOTE.md) (under a page)
- **Output for all 24 messages:** [out/review.md](out/review.md) (human-readable) and [out/results.json](out/results.json)

## Run it

Needs Python 3.9+. No dependencies, no API key, no network.

```bash
python3 triage.py
```

```bash
python3 -m unittest -v
```

`triage.py` reads `data/client-inbox.json`, prints a summary table and writes `out/`. You can
pass another inbox file with the same shape: `python3 triage.py path/to/inbox.json`.

## What it does, per email

1. **Redact.** Aadhaar and phone numbers are stripped before anything else sees the text.
2. **Find references.** Ticket IDs are matched exactly. `sr 40133` → `SR-40133`, but `SR-4011`
   is *not* matched to `SR-40112`. Order IDs (`KH-…`) are matched too.
3. **Classify.** Ordered keyword rules: safety > legal threat > misconduct > documents > vendor >
   sales > refund > cancel > installation > status.
4. **Decide.**

   | Decision | Meaning | Sample count |
   |---|---|---|
   | `READY` | Draft only restates export fields; one-click send | 7 |
   | `REVIEW` | Draft exists, but a person must check or act first | 11 |
   | `ESCALATE` | Safety, legal threat, misconduct, missed visit, 3rd chaser; call today | 4 |
   | `NO_REPLY` | Not a customer; route to Accounts / ignore | 2 |

   A draft can only become `READY` if all of these hold: it is a status question, the ticket
   exists and is well-formed, the visit is not today (the export is a 07:00 snapshot), the slot
   hasn't passed, the export is less than 12 hours old, it's the customer's first email on that
   ticket today, and no personal data had to be removed.
5. **Draft.** Fixed wording plus values copied from the export. It never invents an ETA, a refund
   date or a policy. Status replies go out in Hinglish when the customer wrote in Hinglish
   (m04, m24).

## How I checked it

- I read all 24 emails and wrote down the decision a careful support lead would make *before*
  looking at the output. That table is `EXPECTED` in [test_triage.py](test_triage.py), and the
  first test checks every message against it.
- The other tests cover what I'd least want to get wrong: a safety email is never answered with
  "safe", a malformed ticket never leaks another customer's schedule, Aadhaar and phone numbers
  never appear in any output, and a stale export or a missed slot blocks `READY`.
- I confirmed the tests can fail. Removing the safety rule and loosening ticket validation makes
  4 tests fail.
- A bug the check caught: m08 ("…Aadhaar… *Invoice* also attached") was first classified as a
  **supplier invoice** and routed to Accounts with no reply. Fixed by checking documents before
  vendor, and by dropping the bare word "invoice" as a vendor signal.

## Decisions and trade-offs

- **No LLM in v1, on purpose.** The judgement that matters here is *when not to answer*, and that
  should be auditable rules the ops head can read. A model is the next step for wording and
  long-tail classification, behind the same guardrails, and only ever on redacted text.
- **Keyword rules are brittle.** They work on this sample, but they will misfire on new phrasing.
  That's why every non-trivial case lands in `REVIEW` rather than being sent.
- **Repeat contacts are counted within the batch.** In production this would come from the mail
  thread or the customer's address.

## What I'd change with more time

Replace the 07:00 CSV snapshot with a **live ticket-system lookup at send time**. Today's visits
are exactly the emails customers send most anxiously (m01/m07/m15), and they're the ones a
snapshot gets wrong. With live data, same-day status questions could move from `REVIEW` to `READY`.

## Stretch: running it at 1,800 emails/week

- **Volume:** about 260 emails/day. The rules engine handles that in milliseconds on any machine;
  run it as a mail-inbox webhook or a 5-minute poll that writes to the helpdesk as drafts and tags.
- **If a model is added** (classification plus drafting for `REVIEW` cases, about 1,500 input and
  300 output tokens per email): Claude Haiku 5.5 (US$0.10 / $0.50 per million tokens) costs about
  **US$0.55/week**. Claude Sonnet 5.5 ($2 / $10) costs about **US$11/week (about $47/month)**.
  The model is not where the money goes. The real cost is agent review time, which is what the
  `READY` pile reduces.
- **Effect on workload:** on this sample, about 30% of emails are one-click sends and 8% need no
  reply. The remaining ~60% arrive pre-sorted, pre-routed and pre-drafted.

## Stretch: how the team reviews, corrects and comes to trust it

- Agents see the decision, the *reason*, and the draft side by side (as in `out/review.md`).
- Every send / edit / discard is logged against the decision. **Agreement rate per category** is
  the trust metric.
- Auto-send is turned on per category, only after it clears a threshold (for example 95% unedited
  over 2 weeks). It stays under a daily sample audit and can be switched off instantly.
- Every agent correction becomes a new row in the `EXPECTED` regression table, so the same mistake
  can't come back silently.

## Files

```
triage.py            the pipeline (redact → match → classify → decide → draft)
test_triage.py       tests
data/client-inbox.json   the client's sample (invented data)
out/review.md        review queue for all 24 messages
out/results.json     same, machine-readable
CLIENT_NOTE.md       note to the client
```

## How this was built

Built with an AI coding agent (Claude Code). I gave it the brief and the data. It proposed the
triage-instead-of-auto-reply approach, the rules and the tests, and I reviewed each decision
against the 24 emails. Changes made along the way: fixed the m08 invoice/vendor misclassification,
made dates portable, added Hinglish status replies, and kept "is it safe?" questions out of any
automated wording.
