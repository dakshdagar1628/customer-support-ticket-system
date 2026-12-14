# AI-Based Customer Support Ticket Classification and Priority Management System

Week 3 + Week 4 internship project. A Python prototype that reads customer support tickets, suggests a **category** and a **priority** with a **reason**, and shows everything in a **Streamlit dashboard** where an authorized person can review and correct the results.

> **Important:** the system only *suggests*. It never sends replies and never closes tickets. A human must review urgent or unclear tickets. All data is fictional.

---

## What it does

1. **Reads** tickets from a CSV file and checks them (missing fields, bad email, duplicates, blank messages).
2. **Cleans** the text (removes signatures, symbols, links, extra spaces).
3. **Classifies** each ticket into one of five categories and suggests a priority (Critical, High, Medium, Low).
4. **Explains** each decision (matched keywords and priority signals).
5. **Flags** unclear and urgent tickets for manual review.
6. **Shows** tickets in a dashboard with filters, a detail view, and manual correction.
7. **Accepts new tickets** (single form or CSV upload) and processes them the same way.
8. **Week 4:** recommends the top 3 **knowledge base articles** for a ticket and prepares a **draft reply** with source article ids, a confidence level and a manual-review flag. An authorized user edits the draft and marks it **Approved / Needs Changes / Escalated**.

## Project structure

```
ticket_system/
├── app.py                      Streamlit dashboard (run this)
├── requirements.txt            Python packages needed
├── data/
│   ├── tickets.csv             48 fictional raw tickets (input)
│   ├── labels.csv              Hand-made answer key (used only for testing)
│   ├── extra_tests.csv         12 extra test tickets with answers
│   ├── holdout_tests.csv       30 fresh test tickets with answers
│   ├── clean_tickets.csv       Output of the cleaning step
│   ├── rejected_tickets.csv    Rows that were rejected, with the reason
│   ├── classified_tickets.csv  Output of the classifier (read by the dashboard)
│   ├── knowledge_base.csv      Week 4: 30 fictional help articles (28 active, 2 outdated)
│   ├── knowledge_base.json     Week 4: same articles in JSON (both formats are supported)
│   └── kb_test_tickets.csv     Week 4: 20 test tickets with expected articles and outcome
├── src/
│   ├── ingest.py               Day 2: read CSV, validate fields
│   ├── cleaner.py              Day 2: clean text, remove duplicates
│   ├── classifier.py           Day 3: category, priority, reason, review flag
│   ├── storage.py              Day 4: load tickets, save human corrections
│   ├── intake.py               Day 4: add new tickets (form / CSV upload)
│   ├── auth.py                 Day 4: simple login (demo)
│   ├── make_guide.py           Builds the rules guide from classifier.py
│   ├── kb_ingest.py            Week 4: read + validate + clean knowledge base (CSV/JSON)
│   ├── kb_search.py            Week 4: TF-IDF search, top 3 articles with scores
│   ├── responder.py            Week 4: draft reply, sources, confidence, review rules
│   └── response_store.py       Week 4: save Approved / Needs Changes / Escalated
├── notebooks/
│   ├── day2_cleaning.ipynb     Step-by-step cleaning demo
│   └── day3_classifier.ipynb   Step-by-step classifier demo and accuracy
├── tests/
│   ├── run_tests.py            42 automatic tests (Week 3)
│   └── run_kb_tests.py         48 automatic tests (Week 4)
├── docs/
│   ├── category_and_priority_guide.md   Categories, priority rules, review rules
│   ├── DEMO_SCRIPT.md          What to say and click in the demo
│   ├── GITHUB_STEPS.md         How to publish the project
│   ├── SCREENSHOTS.md          Screenshot checklist
│   ├── kb_retrieval_logic.md   Week 4: how search and draft replies work
│   ├── WEEK4_DEMO_SCRIPT.md    Week 4: demo steps + screenshot list
│   └── Week4_Testing_Report.docx  Week 4 testing report
└── screenshots/                Put your screenshots here
```

## Setup

You need **Python 3.10 or newer** (built and tested on Python 3.12).

```bash
# 1. open a terminal in the project folder
# 2. (recommended) create a virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Mac / Linux

# 3. install packages
pip install -r requirements.txt

# 4. start the dashboard
streamlit run app.py
```

The browser opens at `http://localhost:8501`.
If `data/classified_tickets.csv` is missing, the app builds it automatically from `data/tickets.csv`.

### Demo logins

| Username | Password | Can do |
|---|---|---|
| `support_exec` | `Exec@2026` | View, correct tickets, add new tickets |
| `viewer` | `View@2026` | View only |

These are demo accounts for a prototype. A real system needs proper authentication.

## How to use the dashboard

- **Table:** open tickets first, most urgent first, oldest first.
- **Sidebar filters:** category, priority, status, "only tickets needing manual review", text search.
- **Ticket detail:** pick a ticket to see the message, the system's reason, and why it was flagged.
- **Manual correction** (editor only): change category, priority or status, then **Save**. Saving marks the ticket as reviewed by you. The original system suggestion is kept.
- **Add new tickets** (editor only): open "Add new tickets". Use the form, or upload a CSV with columns `customer_name, customer_email, message` (optional: `channel, received_date`).

## How the logic works

```
tickets.csv -> ingest.py -> cleaner.py -> classifier.py -> classified_tickets.csv -> dashboard
              (validate)    (clean text)   (category,        (+ corrections.csv from humans)
                                            priority,
                                            reason, flag)
```

**Category:** each category has a keyword list. A single word scores 1 point, a two-word phrase scores 2. The category with the most points wins. Small spelling mistakes in keywords are matched too. If two categories tie, the order Billing, then Account Access, then Technical Issue decides.

**Confidence:** points of the winning category divided by all points.

**Priority:** the first level that matches wins.

| Priority | Examples of signals |
|---|---|
| Critical | hacked, fraud, unauthorized, service down, data deleted |
| High | charged twice, locked, deadline, today, "in 30 minutes" |
| Medium | cannot, error, expired, forgot, complaint |
| Low | none of the above |

Questions and feedback can never be High.

**Manual review flag.** A ticket is flagged when:
- it is very short (under 6 words) or no keyword matched (**Unclear**)
- confidence is below 0.6 or two topics tie (**Unclear**)
- priority is Critical or High (**Urgent**)

The full keyword lists are in `docs/category_and_priority_guide.md`. That file is generated from the code, so it always matches. After changing a rule in `classifier.py`, run `python -m src.make_guide`.

## Testing

```bash
python tests/run_tests.py
```

| Result | Count |
|---|---|
| Tests run | 42 |
| Passed | 40 |
| Known limits (documented) | 2 |
| Failed | 0 |

Accuracy against hand-made answer keys:

| Test set | Category | Priority |
|---|---|---|
| 46 sample tickets (rules were tuned on these) | 100% | 100% |
| 30 fresh tickets, old rules | 60% | 53% |
| 30 fresh tickets, new rules | 93% | 93% |

The 93% is probably optimistic: the tickets and the rules were written by the same person. See the testing report for details.


## Week 4: AI-assisted response recommendation

> Suggested responses are **drafts only**. A support executive must review and approve every reply. The app never emails the customer, never closes a ticket, and never promises refunds, prices or timelines.

### How it works

```
ticket message ──> kb_search.py ──> top 3 articles ──> responder.py ──> draft + sources + confidence + status
                   (TF-IDF over                         (template +                    │
                    knowledge_base.csv)                  copied article sentences)      ▼
                                                                         dashboard: edit, then Approved /
                                                                         Needs Changes / Escalated
                                                                         (saved in data/response_reviews.csv)
```

- **Search:** hand-written TF-IDF with cosine similarity (no extra package). Keywords count double, same-category articles get +0.05, scores under 0.10 are ignored. Spelling mistakes are repaired with `difflib` (`lokced -> locked`). Outdated articles are never used.
- **Draft:** fixed greeting/closing + sentences copied from the best article. Because the facts are copied, the draft cannot invent prices, timelines or promises. A checker flags any number, currency or promise word that is not in the source article.
- **Confidence:** High (score ≥ 0.35), Medium (0.20–0.35), Low (< 0.20), None (no article).
- **Draft ready** only when confidence is High and nothing below applies. Otherwise **Manual review**:
  no article found (no draft, the system does not guess) · message too short (draft only asks for details) · Medium/Low confidence · two topics · sensitive case (Critical, hacked, fraud, legal...) · customer asks about price, compensation or "how long".

Full details: `docs/kb_retrieval_logic.md`.

### Using it in the dashboard

1. Choose a ticket in **Ticket detail**. Scroll to **💬 Suggested response**.
2. See the status (✅ Draft ready / ⚠ Manual review), confidence, reasons, the top 3 articles with relevance scores, and the draft with its sources.
3. Log in as `support_exec`, edit the draft, choose **Approved**, **Needs Changes** or **Escalated**, add short feedback, click **Save review**.
   - Approving is blocked if your edited text has a number, price or promise that the articles do not support.
   - Feedback is required for Needs Changes and Escalated.
4. Tick **📚 Show knowledge base** at the bottom to see all articles (outdated ones are marked).

To add or change articles, edit `data/knowledge_base.csv` (columns: `kb_id, title, category, keywords, content, last_updated`, optional `status, replaced_by`). The app reloads it automatically. Bad rows are shown as rejected with a reason.

### Week 4 test results

```bash
python tests/run_kb_tests.py
```

| Result | Count |
|---|---|
| Checks run | 48 |
| Passed | 45 |
| Skipped (need Streamlit installed) | 3 |
| Failed | 0 |

| Measure (20 test tickets) | Result |
|---|---|
| Correct article ranked 1st (16 tickets with a known answer) | 16 / 16 |
| Correct article in top 3 | 16 / 16 |
| "No answer" tickets correctly left without a draft or asking for details | 4 / 4 |
| Correct status (Draft ready / Manual review) | 20 / 20 |
| Drafts with unsupported statements | 0 |
| Drafts using outdated article text | 0 |

Extra check on the 46 Week 3 sample tickets (not written for the knowledge base): 28 got "Draft ready"; on manual reading 25 used the right article and 3 were only partly right. 18 went to manual review. The 100% scores above are optimistic because the same person wrote the articles and the test tickets. See `docs/Week4_Testing_Report.docx`.

### Week 4 limitations

- TF-IDF matches words, not meaning. "Slow dashboard" can match "website down" (this is why Medium confidence goes to manual review).
- The draft copies article sentences, so it can sound a bit stiff and may include a sentence that does not fit the exact question.
- Typo repair can pick a wrong word (`weather -> whether`); it only changes search, never the customer text.
- Two-topic detection only works when the two best articles are from different categories.
- The checker for unsupported statements uses word lists. A promise worded in a new way may not be caught, so human review stays mandatory.
- The knowledge base is small (30 articles), fictional and English only.

## Sample data

`data/tickets.csv` has 48 fictional tickets: 42 normal ones across the five categories, plus 6 deliberately messy ones (a duplicate, a blank message, typos, a vague message, mixed topics, a missing date). After cleaning, 46 tickets remain and 2 are rejected.
All names are invented and all emails end in `@example.com`.

## Known limitations

- Keyword rules do not understand meaning. New wording, sarcasm and slang are missed.
- Spelling mistakes are repaired in category keywords only, not in priority words.
- A ticket about two topics gets one category. It is flagged as mixed so a human checks it.
- The duplicate check finds the same customer with the same text, not reworded copies.
- Small test data (about 90 tickets). The accuracy numbers are not proof for real use.
- The login is a demo. Data is stored in CSV files, not a database.
- Only English is supported.

## Ideas for improvement

- Train a small machine-learning model (TF-IDF with logistic regression) once there are hundreds of labelled tickets.
- Add a synonym list and typo repair for priority words.
- Real authentication and a database.
- Show an audit history of corrections in the dashboard.

## Technology

Python, pandas, Streamlit, difflib, re and math from the standard library (TF-IDF written by hand), Jupyter notebooks for development.
