"""Week 4 Day 4 - Save the support executive's review of a draft reply.

File: data/response_reviews.csv  (append-only history, one row per save)

We only RECORD the decision. Nothing is emailed to the customer and the
ticket is not closed. Sending the reply stays a manual step outside this tool.
"""
from datetime import datetime
import pandas as pd

from src.responder import find_unsupported
from src.storage import DATA, load_view

REVIEWS = DATA / "response_reviews.csv"
DECISIONS = ["Approved", "Needs Changes", "Escalated"]
REVIEW_COLUMNS = ["ticket_id", "decision", "final_draft", "feedback", "source_kb_ids",
                  "system_status", "system_confidence", "reviewed_by", "reviewed_at"]
MAX_FEEDBACK_LEN = 500


def load_reviews():
    if not REVIEWS.exists():
        return pd.DataFrame(columns=REVIEW_COLUMNS)
    return pd.read_csv(REVIEWS, dtype=str).fillna("")


def latest_review(ticket_id):
    """Most recent saved review for a ticket, or None.

    The file is append-only, so the last matching row is the newest one.
    """
    df = load_reviews()
    df = df[df["ticket_id"] == ticket_id]
    if df.empty:
        return None
    return df.iloc[-1].to_dict()


def save_review(ticket_id, decision, final_draft, feedback, result, user, source_texts):
    """Validate and append one review.

    result      : the dict from responder.generate_response (for audit columns)
    source_texts: content of the articles USED in the draft, to re-check an edited draft

    Rules:
      * decision must be Approved, Needs Changes or Escalated
      * Approved needs a non-empty draft
      * Approved is blocked if the (edited) draft has unsupported statements
      * feedback is short text (max 500 characters)
    """
    if decision not in DECISIONS:
        raise ValueError(f"Invalid decision: {decision}")
    if ticket_id not in set(load_view()["ticket_id"]):
        raise ValueError(f"Unknown ticket: {ticket_id}")
    final_draft = (final_draft or "").strip()
    feedback = (feedback or "").strip()
    if len(feedback) > MAX_FEEDBACK_LEN:
        raise ValueError(f"Feedback is too long (max {MAX_FEEDBACK_LEN} characters).")
    if decision == "Approved":
        if not final_draft:
            raise ValueError("Cannot approve an empty draft. Write a reply or choose Escalated.")
        problems = find_unsupported(final_draft, source_texts)
        if problems:
            raise ValueError("Cannot approve: the draft has statements that the knowledge "
                             "articles do not support: " + "; ".join(problems))
    if decision in ("Needs Changes", "Escalated") and not feedback:
        raise ValueError("Please write short feedback when choosing Needs Changes or Escalated.")

    row = pd.DataFrame([{
        "ticket_id": ticket_id, "decision": decision, "final_draft": final_draft,
        "feedback": feedback,
        "source_kb_ids": ";".join(s["kb_id"] for s in result.get("sources", [])),
        "system_status": result.get("status", ""),
        "system_confidence": result.get("confidence", ""),
        "reviewed_by": user,
        "reviewed_at": datetime.now().isoformat(timespec="seconds"),
    }], columns=REVIEW_COLUMNS)
    row.to_csv(REVIEWS, mode="a", header=not REVIEWS.exists(), index=False)
