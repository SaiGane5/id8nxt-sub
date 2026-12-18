**To:** Head of Customer Operations, Kelvin Home Appliances
**Re:** Your support inbox: what we can put in front of the team on Monday

Thank you for sending Thursday's inbox and the ticket export. They were exactly what we needed. We read all 24 emails before building anything, and that changed what we recommend for Monday.

**What we built.** It is a triage tool, not an auto-responder. It reads each email, finds the ticket it mentions, and sorts it into one of four piles, each with a draft reply:

- **Ready** (7 of 24): "when is my visit?" emails. The draft copies the date and slot from your ticket system and adds nothing else. One click to send.
- **Review** (11): a draft exists, but someone has to act first. Examples: cancel a ticket, chase a refund, or assign a technician to an unassigned job.
- **Escalate** (4): a senior person should call today.
- **No reply** (2): a supplier invoice (sent to Accounts) and a sales pitch.

The team still presses send, and nothing goes out on its own. On Thursday's mail that would have saved about a third of the replies outright and given a head start on most of the rest.

**Why we are not switching on fully automatic replies yet.** Four of Thursday's emails show why:

1. *Microwave smelling of burning plastic (m11).* The customer asked "is it safe to use?" An automatic reply to that question is a safety and liability risk. The tool flags it and drafts only "keep it unplugged, we will call you."
2. *Technician asked for ₹500 cash (m20) and third failed repair with a consumer-forum threat (m03).* These need a manager, not a template. The export shows both tickets as **closed**, so a bot would have answered "your service is complete."
3. *Customer who wrote three times about SR-40112 (m01, m07, m15).* The export was taken at 7 am, and the visit was that day. Any automatic reply would have repeated "10 am to 1 pm" to someone who had taken the day off and was still waiting at 12:22.
4. *"SR-4011" (m14).* This is a typo. A model trying to be helpful could match it to another customer's ticket and send them a stranger's visit details. The tool asks the customer to confirm the number instead.

**Things in the request we would push back on:**

- **"Send it all to the model."** One customer emailed their Aadhaar number, saying a technician asked for it (m08). Another included their phone number. We remove identifiers before anything is stored or sent to an AI service. Please also check why a technician asked for Aadhaar over email, and delete that email.
- **Refunds.** Two of the 24 emails are about refunds (m02, m18), and the export holds no order or refund data. Nothing can answer these until we can read your returns system.
- **"Live by Monday."** Monday is realistic for the triage and drafts in front of your three agents. Fully automatic replies should come later, and only for the "Ready" type, once we have measured how often your team sends the draft unchanged.

**What we'd do next (about 2 weeks):**

1. Connect to the live ticket system so that today's visits are never quoted from a morning snapshot.
2. Run the tool in the team's inbox for a week and log every draft that was sent, edited, or thrown away.
3. If around 95% of "Ready" drafts go out unedited, turn on automatic sending for that category only, with an hourly spot-check.
4. Add a model (with personal data removed first) to handle wording the rules miss, such as more Hindi and Hinglish, and new kinds of request. Costs are low: well under US$50 a month at 1,800 emails a week.

Two questions for you: who should receive escalations, and is there an approved wording for safety advice?
