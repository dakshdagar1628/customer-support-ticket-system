"""Week 5 Day 3 - Group similar tickets and suggest possible root causes.

Step 1 - group similar tickets
  * Text of a ticket = description + resolution details (resolution counts half).
  * TF-IDF + cosine similarity (src/text_tools.py), only inside the same category.
  * A ticket joins the group whose average text is most similar, if the
    similarity is at least GROUP_SIMILARITY. Otherwise it starts a new group.
  * Second pass: two groups of the same category are merged when their
    average texts are at least MERGE_SIMILARITY similar (one pass alone
    depends on ticket order and can split one problem into two groups).
  * Groups with at least MIN_GROUP_SIZE tickets are "recurring issues".

Step 2 - for every recurring issue we write two kinds of statements:

  CONFIRMED FINDING  = counted directly from the data, or written by an agent
                       in the resolution notes ("Engineering confirmed ...",
                       "Bug logged BUG-1123 ..."). Always with ticket ids.
  HYPOTHESIS         = a possible root cause that the system guesses from a
                       pattern (time, product, a word many tickets share,
                       month end, reopened tickets, overlap with another group).
                       Always marked "not confirmed" and with the ticket ids
                       that show the pattern. A person must check it.

No external AI service is used, so no ticket data leaves the computer.
"""
import re
from collections import Counter

import pandas as pd

from src.kb_search import raw_words, stem
from src.sla import OPEN_STATUSES
from src.text_tools import centroid, cosine, tfidf_vectors

GROUP_SIMILARITY = 0.30
MERGE_SIMILARITY = 0.3
MIN_GROUP_SIZE = 3
RESOLUTION_WEIGHT = 0.5

# words in resolution notes that mean a person confirmed the cause
CONFIRM_PATTERNS = [r"\bconfirmed\b", r"\broot cause\b", r"\bbug logged\b", r"\bknown bug\b",
                    r"\bBUG-\d+\b"]
# words that often point to a platform, version or channel (used for hypotheses)
SIGNAL_WORDS = {"android", "ios", "iphone", "chrome", "firefox", "safari", "edge", "sms", "2fa",
                "email", "spam", "update", "version", "release", "gateway", "timeout", "upi",
                "card", "samsung", "14", "2.3", "5.2", "peak", "month"}
# different ways customers write the same signal
SIGNAL_PHRASES = {"timed out": "timeout", "times out": "timeout", "time out": "timeout",
                  "two factor": "2fa", "text message": "sms"}
COMMON_TERM_SHARE = 0.4      # a word must be in 40% of the group's tickets
SPIKE_WINDOW_DAYS = 21
SPIKE_SHARE = 0.6            # 60% of the group inside a 3-week window
PRODUCT_SHARE = 0.8
MONTH_END_SHARE = 0.6
REOPEN_SHARE = 0.3


# ============================================================ GROUPING
def _texts(df):
    """Description words + resolution words (resolution counted half)."""
    return df["description"].fillna(""), df["resolution_details"].fillna("")


def group_tickets(df, threshold=GROUP_SIMILARITY):
    """Return a copy of df with a 'group_id' column (G01, G02, ...).

    Tickets with a blank description get no group.
    """
    df = df.copy()
    df["group_id"] = ""
    usable = df[df["description"].str.strip() != ""].sort_values("created_at")
    desc, res = _texts(usable)
    dvec = tfidf_vectors(desc.tolist())
    rvec = tfidf_vectors(res.tolist())
    vectors = {}
    for tid, d, r in zip(usable["ticket_id"], dvec, rvec):
        v = dict(d)
        for w, x in r.items():
            v[w] = v.get(w, 0) + RESOLUTION_WEIGHT * x
        vectors[tid] = v

    groups = []          # each: {"category", "members": [ids], "centre": vector}
    for tid, cat in zip(usable["ticket_id"], usable["category"]):
        best, best_sim = None, threshold
        for g in groups:
            if g["category"] != cat:
                continue
            sim = cosine(vectors[tid], g["centre"])
            if sim >= best_sim:
                best, best_sim = g, sim
        if best is None:
            groups.append({"category": cat, "members": [tid], "centre": vectors[tid]})
        else:
            best["members"].append(tid)
            best["centre"] = centroid([vectors[m] for m in best["members"]])

    # second pass: merge similar groups (repeat until nothing changes)
    merged = True
    while merged:
        merged = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                a, b = groups[i], groups[j]
                if a["category"] == b["category"] and cosine(a["centre"], b["centre"]) >= MERGE_SIMILARITY:
                    a["members"] += b["members"]
                    a["centre"] = centroid([vectors[m] for m in a["members"]])
                    groups.pop(j)
                    merged = True
                    break
            if merged:
                break

    groups.sort(key=lambda g: -len(g["members"]))
    for n, g in enumerate(groups, start=1):
        df.loc[df["ticket_id"].isin(g["members"]), "group_id"] = f"G{n:02d}"
    return df


def _label(part):
    """Short name for a group: most common subcategory + product."""
    sub = part["subcategory"].value_counts().index[0]
    prod = part["product"].value_counts().index[0]
    return f"{sub} ({prod})"


def _ids(series, limit=None):
    ids = sorted(series.tolist())
    if limit and len(ids) > limit:
        return ", ".join(ids[:limit]) + f" ... (+{len(ids) - limit} more)"
    return ", ".join(ids)


# ============================================================ FINDINGS
def analyse_groups(df, spikes=None, min_size=MIN_GROUP_SIZE):
    """Build one summary row per recurring issue (group with >= min_size tickets).

    df must already have 'group_id' (from group_tickets) and SLA columns.
    Returns a list of dicts with keys:
      group_id, label, category, tickets, customers, open, overdue, reopened,
      first_seen, last_seen, ticket_ids, confirmed (list), hypotheses (list),
      needs_investigation (bool), investigation_reason
    Each confirmed / hypothesis item is a dict with "text" and "ticket_ids", and for
    hypotheses a "kind" (started_suddenly, one_product, common_word, month_end,
    reopened, linked) so other code does not need to read the sentence.
    """
    issues = []
    grouped = df[df["group_id"] != ""].groupby("group_id")
    for gid, part in grouped:
        if len(part) < min_size:
            continue
        issues.append(_analyse_one(gid, part, df))
    _add_overlaps(issues, df)
    issues.sort(key=lambda x: (-x["tickets"], x["group_id"]))
    return issues


def _analyse_one(gid, part, all_df):
    n = len(part)
    is_open = part["status"].isin(OPEN_STATUSES)
    confirmed, hypotheses = [], []

    # ---- confirmed: plain counts
    confirmed.append({
        "text": f"{n} tickets from {part['customer_id'].nunique()} customers between "
                f"{part['created_at'].min():%d %b} and {part['created_at'].max():%d %b %Y}; "
                f"{int(is_open.sum())} still open.",
        "ticket_ids": _ids(part["ticket_id"])})
    overdue = part[part["sla_state"] == "Overdue"]
    if len(overdue):
        confirmed.append({"text": f"{len(overdue)} open ticket(s) are past their SLA.",
                          "ticket_ids": _ids(overdue["ticket_id"])})

    # ---- confirmed: cause written in resolution notes by an agent
    notes = part[part["resolution_details"].str.contains("|".join(CONFIRM_PATTERNS),
                                                         case=False, regex=True)]
    if len(notes):
        top_note = notes["resolution_details"].value_counts().index[0]
        sentence = next((s for s in re.split(r"(?<=\.)\s+", top_note)
                         if re.search("|".join(CONFIRM_PATTERNS), s, re.I)), top_note)
        confirmed.append({"kind": "agent_note", "note": sentence.strip(),
                          "text": f"Cause written in resolution notes: \"{sentence.strip()}\"",
                          "ticket_ids": _ids(notes["ticket_id"])})

    # ---- hypothesis: started suddenly (most tickets in one 3-week window)
    dates = part["created_at"].sort_values()
    best_start, best_count = None, 0
    for start in dates:
        count = ((dates >= start) & (dates < start + pd.Timedelta(days=SPIKE_WINDOW_DAYS))).sum()
        if count > best_count:
            best_start, best_count = start, count
    if best_count >= 5 and best_count / n >= SPIKE_SHARE:
        in_window = part[(part["created_at"] >= best_start)
                         & (part["created_at"] < best_start + pd.Timedelta(days=SPIKE_WINDOW_DAYS))]
        hypotheses.append({
            "kind": "started_suddenly", "date": f"{best_start:%d %b}",
            "text": f"{best_count} of {n} tickets came within 3 weeks from {best_start:%d %b}. "
                    f"Possibly linked to a change around that date (release, setting or "
                    f"partner problem).",
            "ticket_ids": _ids(in_window["ticket_id"])})

    # ---- hypothesis: limited to one product (only useful for technical problems,
    #      because billing or account requests are tied to one product anyway)
    prod_counts = part["product"].value_counts()
    if part["category"].iloc[0] == "Technical Issue" and prod_counts.iloc[0] / n >= PRODUCT_SHARE:
        prod = prod_counts.index[0]
        hypotheses.append({
            "kind": "one_product",
            "text": f"{prod_counts.iloc[0]} of {n} tickets are about {prod}. The problem "
                    f"seems to be inside {prod}, not across the whole system.",
            "ticket_ids": _ids(part.loc[part["product"] == prod, "ticket_id"])})

    # ---- hypothesis: a platform / version / channel word many customers use
    #      (descriptions only: resolution notes repeat the agent's own words)
    word_tickets = Counter()
    word_form = {}
    def normalise(text):
        text = text.lower()
        for phrase, word in SIGNAL_PHRASES.items():
            text = text.replace(phrase, word)
        return text

    texts = part["description"].map(normalise)
    for text in texts:
        seen = set()
        for w in raw_words(text) + re.findall(r"\d+\.\d+", text.lower()):
            key = stem(w) if not re.match(r"\d", w) else w
            if w in SIGNAL_WORDS and key not in seen:
                seen.add(key)
                word_tickets[key] += 1
                word_form.setdefault(key, w)
    for key, count in word_tickets.most_common(3):
        if count / n >= COMMON_TERM_SHARE and count >= 3:
            w = word_form[key]
            has = part[texts.str.contains(re.escape(w))]
            hypotheses.append({
                "kind": "common_word", "word": w,
                "text": f"{len(has)} of {n} tickets mention '{w}'. The cause may be related "
                        f"to '{w}'.",
                "ticket_ids": _ids(has["ticket_id"])})

    # ---- hypothesis: month end
    month_end = part[(part["created_at"].dt.day >= 28) | (part["created_at"].dt.day <= 1)]
    if n >= 4 and len(month_end) / n >= MONTH_END_SHARE:
        hypotheses.append({
            "kind": "month_end",
            "text": f"{len(month_end)} of {n} tickets were raised on the last days of a month. "
                    f"Possibly high load when many customers run month-end work.",
            "ticket_ids": _ids(month_end["ticket_id"])})

    # ---- hypothesis: fix does not hold
    reopened = part[part["reopen_count"] > 0]
    if len(reopened) >= 2 and len(reopened) / n >= REOPEN_SHARE:
        hypotheses.append({
            "kind": "reopened",
            "text": f"{len(reopened)} of {n} tickets were reopened. The usual fix or workaround "
                    f"probably does not remove the real cause.",
            "ticket_ids": _ids(reopened["ticket_id"])})

    cat = part["category"].iloc[0]
    reasons = []
    if cat == "Technical Issue" and n >= 5:
        reasons.append(f"{n} technical tickets")
    if is_open.sum() >= 2:
        reasons.append(f"{int(is_open.sum())} still open")
    if len(reopened) >= 2:
        reasons.append(f"{len(reopened)} reopened")
    started_suddenly = any(h["kind"] == "started_suddenly" for h in hypotheses)
    if started_suddenly:
        reasons.append("started suddenly")
    if len(overdue):
        reasons.append(f"{len(overdue)} overdue")
    needs = (cat == "Technical Issue" and n >= MIN_GROUP_SIZE
             and (is_open.sum() >= 2 or len(reopened) >= 2 or (started_suddenly and n >= 8)))

    return {
        "group_id": gid, "label": _label(part), "category": cat, "tickets": n,
        "customers": int(part["customer_id"].nunique()), "open": int(is_open.sum()),
        "overdue": len(overdue), "reopened": len(reopened),
        "first_seen": part["created_at"].min(), "last_seen": part["created_at"].max(),
        "products": ", ".join(prod_counts.index[:2]),
        "ticket_ids": _ids(part["ticket_id"]),
        "confirmed": confirmed, "hypotheses": hypotheses,
        "needs_investigation": needs, "investigation_reason": ", ".join(reasons) if needs else "",
    }


def _add_overlaps(issues, df):
    """Hypothesis: two groups (5+ tickets each, different categories) on the same product
    that both have most of their tickets in the last 4 weeks may be linked."""
    for a in issues:
        for b in issues:
            if a is b or a["category"] == b["category"] or min(a["tickets"], b["tickets"]) < 5:
                continue
            if a["products"].split(", ")[0] != b["products"].split(", ")[0]:
                continue
            a_ids = set(a["ticket_ids"].split(", "))
            b_ids = set(b["ticket_ids"].split(", "))
            a_dates = df.loc[df["ticket_id"].isin(a_ids), "created_at"]
            b_dates = df.loc[df["ticket_id"].isin(b_ids), "created_at"]
            # both groups have most tickets in the last 4 weeks before the latest ticket
            recent = df["created_at"].max() - pd.Timedelta(weeks=4)
            if (a_dates >= recent).mean() >= 0.5 and (b_dates >= recent).mean() >= 0.5:
                recent_b = df[df["ticket_id"].isin(b_ids) & (df["created_at"] >= recent)]
                a["hypotheses"].append({
                    "kind": "linked", "other": b["label"],
                    "text": f"'{b['label']}' ({b['group_id']}) grew at the same time on the same "
                            f"product. The two problems may be connected.",
                    "ticket_ids": _ids(recent_b["ticket_id"])})


def issues_table(issues):
    """Flat table of recurring issues for the dashboard."""
    return pd.DataFrame([{
        "Issue": i["group_id"], "Recurring issue": i["label"], "Tickets": i["tickets"],
        "Customers": i["customers"], "Open": i["open"], "Overdue": i["overdue"],
        "Reopened": i["reopened"], "First seen": f"{i['first_seen']:%Y-%m-%d}",
        "Last seen": f"{i['last_seen']:%Y-%m-%d}",
        "Needs technical investigation": "Yes" if i["needs_investigation"] else "",
    } for i in issues])
