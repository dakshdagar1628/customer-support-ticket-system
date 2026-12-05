"""Day 3 - Rule-based ticket classifier.

Input : clean_message (lowercase text from cleaner.py)
Output: suggested category, suggested priority, confidence, reason,
        and a flag if a human must check the ticket.

This is DECISION SUPPORT only. It never replies and never closes a ticket.
All rules sit at the top of this file, so you can read and change them.
"""
import difflib
import re
import pandas as pd

# ----------------------------------------------------------------------------
# SETTINGS (easy to change and explain)
# ----------------------------------------------------------------------------
TIE_ORDER = ["Billing", "Account Access", "Technical Issue"]  # who wins a tie
CONFIDENCE_THRESHOLD = 0.6     # below this -> manual review
MIN_WORDS = 6                  # shorter message -> too vague -> manual review
FUZZY_CUTOFF = 0.88            # how close a typo must be to a keyword (0 to 1)
REVIEW_PRIORITIES = ["Critical", "High"]   # urgent tickets: human must confirm
CAPPED_CATEGORIES = ["Product/Service Query", "General Feedback"]  # max priority Medium

# Words that point to a category. Two-word phrases score 2 points, single words 1.
CATEGORY_KEYWORDS = {
    "Technical Issue": [
        "error", "crash", "bug", "slow", "slowly", "upload", "down", "broken",
        "broke", "freeze", "frozen", "blurry", "button", "missing", "deleted",
        "glitch", "outage", "timeout", "screen", "checkout", "api",
        "spelling", "misspelled", "tooltip", "font", "layout", "alignment",
        "not working", "not showing", "not loading", "keeps loading",
        "not responding", "no results", "never confirms", "cannot complete",
        "cannot open", "cant open", "wont open", "not opening", "wont load",
        "stopped working", "stopped returning", "white screen", "blank screen",
    ],
    "Billing": [
        "charge", "charging", "overcharge", "refund", "invoice", "payment",
        "billing", "bill", "subscription", "deducted", "gst", "renewal", "card",
        "amount", "money", "cancelled", "cancel", "fee", "receipt", "paid",
        "purchase", "bank",
    ],
    "Account Access": [
        "login", "log in", "logged", "logged out", "sign in", "password", "reset",
        "lock", "otp", "2fa", "authentication", "two factor", "verification",
        "verify", "hacked", "username", "account", "profile", "second user",
        "access", "accessed", "email address", "team member", "workspace",
        "logout", "log out",
    ],
    "Product/Service Query": [
        "difference", "available", "plan", "license", "sales", "pricing",
        "discount", "include", "hours", "android", "ios", "export", "excel",
        "privacy", "contract", "compliance", "premium", "integrate",
        "integration", "trial", "upgrade", "downgrade", "student", "cost",
        "evaluating", "product", "how much", "single sign on", "sso",
    ],
    "General Feedback": [
        "thank", "great", "suggestion", "please add", "loved", "love", "unhappy",
        "confusing", "dark mode", "design", "keep it up", "complaining",
        "helpful", "tutorial", "wait times", "nice", "awesome", "excellent",
        "amazing", "feedback", "appreciate", "disappointing", "disappointed",
        "frustrated", "would be nice", "complaint",
    ],
}

# Priority signals. First level that matches wins (Critical > High > Medium).
# A signal starting with "re:" is a pattern (regular expression).
CRITICAL_SIGNALS = [
    # security / fraud
    "hacked", "fraud", "unauthorized", "unauthorised", "stolen", "breach",
    "compromised", "unknown person", "without my permission", "without my consent",
    "identity theft", "scam", "another country",
    # data loss
    "deleted", "data loss",
    # whole service broken
    "website has been down", "website is down", "entire website", "site is down",
    "service is down", "server is down", "system is down", "entire system",
    "completely down", "completely broken", "outage", "all our users",
    "nobody can", "no one can", "losing sales",
]
HIGH_SIGNALS = [
    # money problems
    "twice", "double charge", "charged again", "charged but", "overcharged",
    "not received", "not arrived",
    # blocked
    "locked", "stuck", "crash", "cannot proceed", "cannot complete", "never confirms",
    # time pressure
    "deadline", "urgent", "urgently", "asap", "immediately", "today", "tomorrow",
    "tonight", "right now", "meeting", "presentation", "audit",
    r"re:\b(in|within)\s+(\d+|an?|one|two|three|a few)\s+(minutes?|hours?)\b",
    r"re:\b(before|by)\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
]
MEDIUM_SIGNALS = [
    "cannot", "cant", "unable", "not working", "not showing", "not arriving",
    "no results", "error", "wrong", "incorrect", "invalid", "higher", "expired",
    "forgot", "reset", "otp", "gst", "renewal", "cancelled", "sales", "license",
    "contract", "compliance", "freeze", "frozen", "blank screen", "white screen",
    "did not get", "didnt get", "never received", "extra fee", "extra charge",
    "money back", "investigate", "never signed up", "delete my account",
    "close my account", "very slow", "taking too long", "takes too long",
    "unhappy", "complaining", "complaint", "frustrated", "unacceptable",
    "third time", "fourth",
    r"re:\blogg(ed|ing)\s+(me\s+)?out\b",
]
CALM_PHRASES = ["not urgent", "no rush", "not a big deal"]  # lower the alarm

# ----------------------------------------------------------------------------
# MATCHING HELPERS
# ----------------------------------------------------------------------------
# allow simple endings so "invoice" also finds "invoices", "crash" -> "crashes"
_SUFFIX = r"(?:s|es|d|ed|ing)?"


def _pattern(word):
    """Turn a signal into a compiled pattern. 're:' means it is already a regex."""
    if word.startswith("re:"):
        return re.compile(word[3:])
    return re.compile(r"\b" + re.escape(word) + _SUFFIX + r"\b")


_CAT_PATTERNS = {
    cat: {kw: _pattern(kw) for kw in kws} for cat, kws in CATEGORY_KEYWORDS.items()
}
# single words (5+ letters) we try to match with typos, e.g. "pasword" -> "password"
_FUZZY_WORDS = {
    kw: cat
    for cat, kws in CATEGORY_KEYWORDS.items()
    for kw in kws
    if " " not in kw and len(kw) >= 5
}


def _find_matches(text):
    """Return {category: {keyword: points}} for this text."""
    found = {cat: {} for cat in CATEGORY_KEYWORDS}

    # 1) exact matches
    for cat, pats in _CAT_PATTERNS.items():
        for kw, pat in pats.items():
            if pat.search(text):
                found[cat][kw] = 2 if " " in kw else 1

    # 2) typo matches (fuzzy) for words that did not match exactly
    for token in set(text.split()):
        if len(token) < 4:
            continue
        if any(p.fullmatch(token) for pats in _CAT_PATTERNS.values() for p in pats.values()):
            continue  # already an exact hit
        close = difflib.get_close_matches(token, list(_FUZZY_WORDS), n=1, cutoff=FUZZY_CUTOFF)
        if close:
            kw = close[0]
            found[_FUZZY_WORDS[kw]][f"{kw} (typo: {token})"] = 1
    return found


def _any_match(text, words):
    """Return the signals found in text (for regex signals: the matched text)."""
    hits = []
    for w in words:
        m = _pattern(w).search(text)
        if m:
            hits.append(m.group(0) if w.startswith("re:") else w)
    return hits


# ----------------------------------------------------------------------------
# CATEGORY
# ----------------------------------------------------------------------------
def classify_category(text):
    """Return (category, confidence, matched, note).

    confidence = top score / total score of all categories.
    """
    matched = _find_matches(text)
    scores = {cat: sum(m.values()) for cat, m in matched.items()}
    total = sum(scores.values())
    if total == 0:
        return "Unclear", 0.0, {}, "no keyword matched"

    top = max(scores.values())
    leaders = [c for c, s in scores.items() if s == top]
    confidence = round(top / total, 2)
    note = ""

    if len(leaders) == 1:
        category = leaders[0]
    else:
        in_order = [c for c in TIE_ORDER if c in leaders]
        if in_order:                       # tie-break rule from the guide
            category = in_order[0]
            note = f"tie between {', '.join(leaders)}; chose {category} by tie-break order"
        else:                              # e.g. Query vs Feedback: do not guess
            return "Unclear", confidence, matched[leaders[0]], f"tie between {', '.join(leaders)}"

    return category, confidence, matched[category], note


# ----------------------------------------------------------------------------
# PRIORITY
# ----------------------------------------------------------------------------
def classify_priority(text, category="Unclear"):
    """Return (priority, list_of_signal_words).

    Questions and feedback cannot be High: a human asking about plans, or
    giving feedback, is never as urgent as a broken service or money problem.
    """
    calm = any(p in text for p in CALM_PHRASES)
    for p in CALM_PHRASES:          # remove "not urgent" so "urgent" is not matched
        text = text.replace(p, " ")

    crit = _any_match(text, CRITICAL_SIGNALS)
    if crit:
        return "Critical", crit

    high = _any_match(text, HIGH_SIGNALS)
    if high:
        if calm:
            return "Medium", high + ["(calm wording: capped at Medium)"]
        if category in CAPPED_CATEGORIES:
            return "Medium", high + [f"(capped at Medium for {category})"]
        return "High", high

    med = _any_match(text, MEDIUM_SIGNALS)
    if med:
        return "Medium", med
    return "Low", []


# ----------------------------------------------------------------------------
# ONE TICKET
# ----------------------------------------------------------------------------
def classify_ticket(text):
    """Classify one clean message. Return a dict of results."""
    text = text if isinstance(text, str) else ""
    category, confidence, matched, note = classify_category(text)
    priority, signals = classify_priority(text, category)

    unclear, urgent = [], []
    if len(text.split()) < MIN_WORDS:
        unclear.append(f"message too short (under {MIN_WORDS} words)")
        category = "Unclear"
    if category == "Unclear" and not unclear:
        unclear.append(note or "category unclear")
    elif category != "Unclear" and confidence < CONFIDENCE_THRESHOLD:
        unclear.append(f"low confidence ({confidence})")
    if note.startswith("tie") and category != "Unclear":
        unclear.append("mixed topics")
    if priority in REVIEW_PRIORITIES:
        urgent.append(f"{priority} priority: human must confirm")

    review_type = ("Unclear + Urgent" if unclear and urgent
                   else "Unclear" if unclear else "Urgent" if urgent else "")

    kw = ", ".join(matched.keys()) if matched else "none"
    sig = ", ".join(signals) if signals else "none"
    reason = (f"Category '{category}' (confidence {confidence}): matched keywords: {kw}. "
              f"Priority '{priority}': signals: {sig}.")
    if note:
        reason += f" Note: {note}."

    return {
        "suggested_category": category,
        "suggested_priority": priority,
        "confidence": confidence,
        "matched_keywords": kw,
        "priority_signals": sig,
        "needs_review": bool(unclear or urgent),
        "review_type": review_type,
        "review_reasons": "; ".join(unclear + urgent),
        "reason": reason,
    }


# ----------------------------------------------------------------------------
# WHOLE TABLE
# ----------------------------------------------------------------------------
def classify_dataframe(df, text_col="clean_message"):
    """Add classification columns to a DataFrame of clean tickets."""
    results = pd.DataFrame([classify_ticket(t) for t in df[text_col]], index=df.index)
    return pd.concat([df, results], axis=1)
