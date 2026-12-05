"""Build docs/category_and_priority_guide.md straight from classifier.py.

Why: the guide and the code can never disagree if the guide is made from the code.
Run after you change any rule:   python -m src.make_guide
"""
from pathlib import Path

from src import classifier as c

OUT = Path(__file__).resolve().parent.parent / "docs" / "category_and_priority_guide.md"

MEANING = {
    "Technical Issue": "Product or website not working as it should",
    "Billing": "Money, payment, invoice, refund, subscription charge",
    "Account Access": "Login, password, locked, verification, profile or user change",
    "Product/Service Query": "Question about plans, features, availability, sales",
    "General Feedback": "Praise, complaint about experience, suggestion",
}


def _words(items):
    # "|" would break a markdown table, so escape it
    return ", ".join(f"`{(i[3:] if i.startswith('re:') else i).replace('|', chr(92) + '|')}`" for i in items)


def build():
    lines = [
        "# Category and Priority Guide",
        "",
        "> Generated from `src/classifier.py` by `src/make_guide.py`. Do not edit by hand:",
        "> change the rules in `classifier.py`, then run `python -m src.make_guide`.",
        "",
        "Prototype for support-team decision support. All suggestions need human review.",
        "No auto-reply. No auto-close.",
        "",
        "## 1. Categories and keywords",
        "",
        "Two-word phrases score 2 points, single words 1 point. Category with most points wins.",
        "Simple endings (s, ed, ing) also match. Small typos are matched on words of 5+ letters.",
        "",
        "| Category | Meaning | Keywords |",
        "|---|---|---|",
    ]
    for cat, words in c.CATEGORY_KEYWORDS.items():
        lines.append(f"| {cat} | {MEANING[cat]} | {_words(words)} |")
    lines += [
        "| Unclear (system label) | Too vague to classify | no strong match, or tie between topics |",
        "",
        f"**Tie-break order:** {' > '.join(c.TIE_ORDER)}. "
        "Other ties go to Manual Review.",
        "",
        "## 2. Priority levels",
        "",
        "First level that matches wins: Critical, then High, then Medium, else Low.",
        "",
        "| Priority | Meaning | Signals (any one is enough) | Target first response |",
        "|---|---|---|---|",
        f"| **Critical** | Service down, data loss, hacking or fraud | {_words(c.CRITICAL_SIGNALS)} | Within 1 hour |",
        f"| **High** | Money problem, blocked user, time pressure | {_words(c.HIGH_SIGNALS)} | Within 4 hours |",
        f"| **Medium** | Partial problem or normal request | {_words(c.MEDIUM_SIGNALS)} | Within 1 working day |",
        "| **Low** | Question, feedback, cosmetic issue | none of the above | Within 2 working days |",
        "",
        "Extra rules:",
        f"- Calm wording ({_words(c.CALM_PHRASES)}) removes the alarm word and caps priority at Medium.",
        f"- {' and '.join(c.CAPPED_CATEGORIES)} are capped at Medium unless a Critical signal appears.",
        "",
        "## 3. Manual Review rule",
        "",
        "A ticket is flagged when any of these is true:",
        f"- message shorter than {c.MIN_WORDS} words",
        "- no keyword matched, or two topics tie (cannot decide)",
        f"- confidence below {c.CONFIDENCE_THRESHOLD}",
        f"- priority is {' or '.join(c.REVIEW_PRIORITIES)} (urgent: human must confirm)",
        "",
        "The flag clears when a human saves the ticket in the dashboard.",
        "",
        "## 4. Known limits",
        "- Keyword rules miss new wording, sarcasm and heavy typos.",
        "- A mixed-topic ticket gets one category only.",
        "- Rules were tuned on the sample tickets, so accuracy there is higher than on new tickets.",
        "- Duplicate check misses reworded copies.",
        "",
        "## 5. Data notes",
        "- `data/tickets.csv` = input only. `data/labels.csv` = hand-made answer key, used only for testing.",
        "- `data/extra_tests.csv` (12) and `data/holdout_tests.csv` (30) = extra test tickets with answers.",
        "- All names and emails (`@example.com`) are fictional.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print("written:", OUT)
