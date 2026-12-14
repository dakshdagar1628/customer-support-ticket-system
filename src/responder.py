"""Week 4 Day 3 - Suggested response (draft reply) generator.

Approach: TEMPLATE + EXTRACTIVE.
  * The greeting, thank-you and closing lines are fixed templates.
  * The helpful part of the reply is copied from the retrieved knowledge
    article sentences, word for word. We do not write new facts.
  * So the draft cannot invent prices, timelines, refunds or promises.
    A checker (find_unsupported) double-checks this, and is also used on
    drafts edited by a support executive.

Every result is a DRAFT. A support executive must review and approve it.
Nothing here sends email or closes a ticket.
"""
import re

from src.classifier import CRITICAL_SIGNALS, MIN_WORDS

# ----------------------------------------------------------------------------
# SETTINGS
# ----------------------------------------------------------------------------
HIGH_SCORE = 0.35          # top article score for "High" confidence
MEDIUM_SCORE = 0.20        # top article score for "Medium" confidence (below = Low)
TWO_TOPIC_RATIO = 0.85     # 2nd article this close to the 1st (other category) = two topics
MAX_SENTENCES = 4          # sentences copied from one article

STATUS_READY = "Draft ready"          # still needs human approval before use
STATUS_REVIEW = "Manual review"       # system is not sure / sensitive case

# Topics a draft must never answer on its own (prices, refunds, timelines, legal).
COMMITMENT_REQUESTS = [
    "price", "pricing", "cost", "how much", "discount", "quote",
    "compensation", "compensate", "when will", "how long", "how many days",
    "guarantee", "legal", "lawyer", "court", "police", "consumer forum",
]
# Extra sensitive words (on top of the Week 3 Critical signals).
SENSITIVE_WORDS = ["legal", "lawyer", "court", "police", "sue", "consumer forum",
                   "personal data", "gdpr", "chargeback", "dispute", "report you",
                   "delete my data", "rude", "abusive", "harass"]

# Words/phrases that are promises or facts. If a draft has one that is not in
# the source articles, it is flagged as unsupported.
PROMISE_PHRASES = [
    "we will refund", "refund will", "you will get a refund", "refund has been",
    "guarantee", "guaranteed", "promise", "compensation", "free of charge",
    "discount", "within", "by tomorrow", "by today", "today", "tomorrow",
    "immediately", "right away", "asap", "has been fixed", "is fixed",
    "we have fixed", "has been resolved", "ticket is closed", "closed your ticket",
    "has been credited", "will be credited",
]
MONEY_RE = re.compile(r"(₹|\$|€|£|\brs\b\.?|\binr\b|\brupees?\b|\bdollars?\b)", re.I)
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")

CATEGORY_OPENING = {
    "Technical Issue": "Sorry for the trouble you are facing.",
    "Billing": "We understand billing questions are important.",
    "Account Access": "We understand how important it is to get into your account.",
    "Product/Service Query": "Thanks for your interest in our product.",
    "General Feedback": "We appreciate you taking the time to write to us.",
}


# ----------------------------------------------------------------------------
# HELPERS
# ----------------------------------------------------------------------------
def _contains(text, phrase):
    return re.search(r"\b" + re.escape(phrase) + r"\b", text) is not None


def _sentences(text):
    """Split article content into sentences."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _first_name(name):
    name = (name or "").strip()
    return name.split()[0] if name else "there"


def find_unsupported(draft, source_texts):
    """Return a list of statements in the draft that the sources do not support.

    Checks: numbers, money symbols, promise/timeline phrases.
    The fixed template lines do not contain any of these, so anything found
    came from editing or from a bug.
    """
    draft_l = (draft or "").lower()
    source_l = " ".join(source_texts).lower()
    issues = []
    source_numbers = set(NUMBER_RE.findall(source_l))
    for num in sorted(set(NUMBER_RE.findall(draft_l))):
        if num not in source_numbers:
            issues.append(f"number '{num}' is not in any source article")
    for m in sorted(set(x.lower() for x in MONEY_RE.findall(draft or ""))):
        if m not in source_l:
            issues.append(f"money amount/currency '{m.strip()}' is not in any source article")
    for phrase in PROMISE_PHRASES:
        if _contains(draft_l, phrase) and not _contains(source_l, phrase):
            issues.append(f"promise or timeline '{phrase}' is not in any source article")
    return issues


def _confidence(top_score):
    if top_score >= HIGH_SCORE:
        return "High"
    if top_score >= MEDIUM_SCORE:
        return "Medium"
    return "Low"


# ----------------------------------------------------------------------------
# MAIN FUNCTION
# ----------------------------------------------------------------------------
def generate_response(ticket, index):
    """Build a draft reply for one ticket.

    ticket: dict with message, customer_name, category, priority
            (category/priority come from the Week 3 classifier or a human)
    index : kb_search.KnowledgeBaseIndex

    Returns a dict:
      draft, status, confidence, sources (list of {kb_id, title, score}),
      articles (top 3 search results), review_reasons (list), notes (list),
      unsupported (list), typo_fixes (list)
    """
    message = ticket.get("message", "") or ""
    category = ticket.get("category", "Unclear") or "Unclear"
    priority = ticket.get("priority", "") or ""
    text_l = " ".join(re.sub(r"[^a-z0-9\s]", " ", message.lower()).split())

    found = index.search(message, None if category == "Unclear" else category)
    results = found["results"]
    reasons, notes = [], []

    # ---- 1. decide what can be used -------------------------------------
    too_short = len(text_l.split()) < MIN_WORDS
    if not results:
        confidence = "None"
        reasons.append("no knowledge article matched: needs manual review, the system will not guess")
    else:
        confidence = _confidence(results[0]["score"])
        if confidence == "Low":
            reasons.append(f"low confidence: best article score {results[0]['score']} "
                           f"is below {MEDIUM_SCORE}")
        elif confidence == "Medium":
            # Testing on the Week 3 tickets showed many Medium matches were the
            # wrong article, so a human must check that the article fits.
            reasons.append(f"medium confidence: best article score {results[0]['score']} "
                           f"is below {HIGH_SCORE}, check that the article really answers the question")
    if too_short:
        reasons.append(f"missing information: message is under {MIN_WORDS} words")
    elif category == "Unclear":
        reasons.append("Week 3 classifier could not decide the category")

    two_topics = (len(results) >= 2
                  and results[1]["category"] != results[0]["category"]
                  and results[1]["score"] >= TWO_TOPIC_RATIO * results[0]["score"])
    if two_topics:
        reasons.append("ticket seems to ask about two different topics")

    sensitive = [w for w in CRITICAL_SIGNALS + SENSITIVE_WORDS if _contains(text_l, w)]
    if priority == "Critical" or sensitive:
        why = ", ".join(sensitive) if sensitive else "Critical priority"
        reasons.append(f"sensitive case ({why}): must be escalated to a senior person")

    asks = [w for w in COMMITMENT_REQUESTS if _contains(text_l, w)]
    if asks:
        reasons.append(f"customer asks about {', '.join(asks)}: the draft does not answer this, "
                       "a human must decide")

    for old in found["outdated"]:
        if old["score"] < MEDIUM_SCORE:
            continue          # weak match, not worth a warning
        notes.append(f"outdated article {old['kb_id']} ('{old['title']}') also matched; "
                     f"it was NOT used (replaced by {old['replaced_by'] or 'a newer article'})")
    if found["typo_fixes"]:
        notes.append("similar words used for search (spelling / word form): " + ", ".join(found["typo_fixes"]))

    # ---- 2. which articles go into the draft ----------------------------
    usable = [r for r in results if r["score"] >= MEDIUM_SCORE]
    if two_topics:
        used = usable[:2]
    else:
        used = usable[:1]

    # ---- 3. write the draft -----------------------------------------------
    name = _first_name(ticket.get("customer_name"))
    if used:
        lines = [f"Hi {name},", "",
                 "Thank you for contacting us. " + CATEGORY_OPENING.get(used[0]["category"], ""), ""]
        for art in used:
            lines.append(f"Here is what our help article \"{art['title']}\" says:")
            for s in _sentences(art["content"])[:MAX_SENTENCES]:
                lines.append(f"- {s}")
            lines.append("")
        lines += ["If this does not solve the problem, please reply to this message "
                  "with more details and our team will check it.", "",
                  "Regards,", "Customer Support Team"]
        draft = "\n".join(lines)
    elif too_short:
        # safe holding reply that only asks for details
        draft = "\n".join([
            f"Hi {name},", "",
            "Thank you for contacting us. To help you correctly, could you please share "
            "a few more details?",
            "- What were you trying to do?",
            "- What happened instead? Please add any error message or a screenshot.",
            "- Which page, app or device were you using?", "",
            "Regards,", "Customer Support Team"])
    else:
        draft = ""   # no reliable source: we do not guess

    sources = [{"kb_id": a["kb_id"], "title": a["title"], "score": a["score"]} for a in used]
    unsupported = find_unsupported(draft, [a["content"] for a in used])
    if unsupported:
        reasons.append("draft has unsupported statements")

    return {
        "draft": draft,
        "status": STATUS_REVIEW if reasons else STATUS_READY,
        "confidence": confidence,
        "sources": sources,
        "articles": results,
        "review_reasons": reasons,
        "notes": notes,
        "unsupported": unsupported,
        "typo_fixes": found["typo_fixes"],
    }
