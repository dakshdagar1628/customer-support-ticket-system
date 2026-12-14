# Week 4 - Knowledge Base Search and Draft Reply Logic

This file explains how the response recommendation module works, so it can be
explained in the demo without reading the code.

## 1. Knowledge base

- File: `data/knowledge_base.csv` (same articles also in `data/knowledge_base.json`).
- 30 fictional articles: 28 **Active** + 2 **Outdated** (kept on purpose, to test conflicting knowledge).
- Columns:

| Column | Mandatory | Meaning |
|---|---|---|
| kb_id | yes | `KB001`, `KB002`, ... must be unique |
| title | yes | short title shown to the support executive |
| category | yes | one of the 5 Week 3 categories |
| keywords | yes | words separated by `;` |
| content | yes | the article text (min 5 words) |
| last_updated | yes | date `YYYY-MM-DD` |
| status | no | `Active` (default) or `Outdated` |
| replaced_by | no | for outdated articles: id of the newer article |

`src/kb_ingest.py` reads CSV or JSON, checks the mandatory fields, cleans html and
extra spaces, and rejects bad rows with a reason (missing field, duplicate id,
wrong id format, unknown category, wrong date, too short).

## 2. Search (`src/kb_search.py`) - TF-IDF written by hand

1. Ticket text and every article are cleaned with the same `clean_text()` used in Week 3.
2. Stopwords (`the`, `my`, `please`, ...) are removed, and words are stemmed with a
   very small stemmer (`crashes -> crash`, `loading -> load`).
3. Article text = title + keywords (counted 2 times) + content.
4. Each word gets a TF-IDF weight:
   - TF = times the word appears in the article / number of words in the article
   - IDF = log((1 + number of articles) / (1 + articles that have the word)) + 1
5. Score = cosine similarity between the ticket vector and the article vector (0 to 1).
6. +0.05 bonus if the article category is the same as the ticket category.
7. Articles with score below **0.10** are ignored (not a useful match).
8. Top **3 Active** articles are returned. Outdated articles are never returned for
   use; if one matches, it is reported in a note.
9. Spelling mistakes: a ticket word not found in the articles is replaced by the
   closest article word (`difflib`, similarity >= 0.8), e.g. `lokced -> locked`.

Why not scikit-learn? The project already runs on pandas + Streamlit only. A
hand-written TF-IDF is about 60 lines, needs no new package, and every step can be
explained. With hundreds of articles, `sklearn.feature_extraction.text.TfidfVectorizer`
would be a better choice.

## 3. Draft reply (`src/responder.py`) - template + extractive

- Greeting, thank-you line and closing are fixed templates.
- The helpful part is **copied sentence by sentence** from the top article (max 4 sentences).
  We do not write new facts, so no invented prices, timelines, refunds or promises.
- The draft always shows which article ids/titles were used.
- `find_unsupported()` double-checks a draft: any number, currency, or promise /
  timeline phrase (`within`, `guarantee`, `we will refund`, `today`, ...) that is not
  in the source articles is flagged. The same check runs when a support executive
  edits a draft and tries to **Approve** it.

### Confidence

| Top article score | Confidence |
|---|---|
| >= 0.35 | High |
| 0.20 - 0.35 | Medium |
| < 0.20 | Low |
| no article | None |

### When does a ticket go to "Manual review"?

| Rule | What the draft looks like |
|---|---|
| No article matched | **No draft.** The system does not guess. |
| Message under 6 words | Polite reply that only asks for more details |
| Low or Medium confidence | Draft shown, but a human must check the article fits |
| Week 3 category is Unclear | Draft shown if an article matched |
| Two different topics (2nd article from another category scores >= 85% of the 1st) | Draft uses both articles |
| Sensitive: Critical priority, or words like hacked, fraud, unauthorized, legal, lawyer, police, chargeback, dispute, rude | Draft shown, must be escalated |
| Customer asks about price, cost, discount, compensation, "how long", "when will" | Draft does not answer this part |
| Draft has an unsupported statement | Flagged |

Only **High confidence with none of the above** is shown as **Draft ready**. Even then a
human must approve it. Nothing is ever sent or closed automatically.

## 4. Review (`src/response_store.py`)

The editor can edit the draft and choose **Approved / Needs Changes / Escalated** with
short feedback. Saved in `data/response_reviews.csv` (append-only, keeps history).

- Approved: draft must not be empty and must pass `find_unsupported()`.
- Needs Changes / Escalated: feedback is required.
- Saving does **not** change the ticket status, does **not** email the customer.
