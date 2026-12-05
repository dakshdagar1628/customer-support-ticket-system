"""Day 4 - Load tickets for the dashboard and save manual corrections.

Files and their jobs:
  data/classified_tickets.csv : classifier output for the sample dataset. Rebuildable.
  data/incoming_tickets.csv   : new tickets added in the dashboard (raw form).
  data/corrections.csv        : what a human changed. Append-only history.

The dashboard shows: suggestion, then human correction on top (if any).
Why: we keep the AI suggestion for audit, and re-running the classifier
does not erase human work.
"""
import os
from datetime import datetime
from pathlib import Path
import pandas as pd

from src.classifier import classify_dataframe
from src.cleaner import clean_tickets, prepare_data
from src.ingest import validate_rows

BASE = Path(__file__).resolve().parent.parent
# TICKET_DATA_DIR lets the test script use a temporary copy, so tests never touch real data
DATA = Path(os.environ.get("TICKET_DATA_DIR", BASE / "data"))
RAW = DATA / "tickets.csv"
CLEAN = DATA / "clean_tickets.csv"
REJECTED = DATA / "rejected_tickets.csv"
CLASSIFIED = DATA / "classified_tickets.csv"
INCOMING = DATA / "incoming_tickets.csv"
CORRECTIONS = DATA / "corrections.csv"

CATEGORIES = ["Technical Issue", "Billing", "Account Access",
              "Product/Service Query", "General Feedback", "Unclear"]
PRIORITIES = ["Critical", "High", "Medium", "Low"]
STATUSES = ["New", "In Progress", "Resolved"]
CORRECTION_COLUMNS = ["ticket_id", "category", "priority", "status", "edited_by", "edited_at"]

TEXT_COLUMNS = ["matched_keywords", "priority_signals", "review_reasons", "reason"]
NEEDED_COLUMNS = {"review_type", "needs_review", "reason", "suggested_category"}


def _ensure_classified():
    """Build the classified file from the raw CSV if it is missing or out of date."""
    if CLASSIFIED.exists() and NEEDED_COLUMNS.issubset(pd.read_csv(CLASSIFIED, nrows=0).columns):
        return
    clean, _, _ = prepare_data(RAW, CLEAN, REJECTED)
    classify_dataframe(clean).to_csv(CLASSIFIED, index=False)


def load_incoming_raw():
    """Raw rows added through the dashboard (empty table if none)."""
    if not INCOMING.exists():
        return pd.DataFrame()
    return pd.read_csv(INCOMING, dtype=str)


def _classified_incoming():
    raw = load_incoming_raw()
    if raw.empty:
        return pd.DataFrame()
    valid, _ = validate_rows(raw)
    clean, _ = clean_tickets(valid)
    clean["received_date"] = clean["received_date"].dt.strftime("%Y-%m-%d")
    return classify_dataframe(clean)


def load_corrections():
    if not CORRECTIONS.exists():
        return pd.DataFrame(columns=CORRECTION_COLUMNS)
    return pd.read_csv(CORRECTIONS, dtype=str)


def load_view():
    """Return one row per ticket with final values (suggestion + human correction)."""
    _ensure_classified()
    df = pd.read_csv(CLASSIFIED)
    extra = _classified_incoming()
    if not extra.empty:
        df = pd.concat([df, extra], ignore_index=True)

    df[TEXT_COLUMNS] = df[TEXT_COLUMNS].fillna("")
    df["review_type"] = df["review_type"].fillna("")
    df["received_date"] = df["received_date"].fillna("Unknown")

    df = df.rename(columns={"suggested_category": "ai_category",
                            "suggested_priority": "ai_priority",
                            "status": "ai_status"})
    df["category"], df["priority"], df["status"] = df["ai_category"], df["ai_priority"], df["ai_status"]
    df["reviewed"] = False
    df["edited_by"] = ""

    corr = load_corrections()
    if not corr.empty:
        last = corr.sort_values("edited_at").drop_duplicates("ticket_id", keep="last")
        df = df.merge(last, on="ticket_id", how="left", suffixes=("", "_fix"))
        fixed = df["category_fix"].notna()
        df.loc[fixed, "category"] = df.loc[fixed, "category_fix"]
        df.loc[fixed, "priority"] = df.loc[fixed, "priority_fix"]
        df.loc[fixed, "status"] = df.loc[fixed, "status_fix"]
        df.loc[fixed, "reviewed"] = True
        df["edited_by"] = df["edited_by_fix"].fillna("")
        df = df.drop(columns=[c for c in df.columns if c.endswith("_fix")] + ["edited_at"], errors="ignore")

    # was the human value different from the AI suggestion?
    df["is_corrected"] = ((df["category"] != df["ai_category"])
                          | (df["priority"] != df["ai_priority"])
                          | (df["status"] != df["ai_status"]))
    # flag stays only until a human has looked at the ticket
    df["needs_review"] = df["needs_review"].astype(bool) & ~df["reviewed"]
    return df


def save_correction(ticket_id, category, priority, status, user):
    """Validate and append one correction. Saving also counts as 'human reviewed'."""
    if category not in CATEGORIES:
        raise ValueError(f"Invalid category: {category}")
    if priority not in PRIORITIES:
        raise ValueError(f"Invalid priority: {priority}")
    if status not in STATUSES:
        raise ValueError(f"Invalid status: {status}")
    if ticket_id not in set(load_view()["ticket_id"]):
        raise ValueError(f"Unknown ticket: {ticket_id}")

    row = pd.DataFrame([{
        "ticket_id": ticket_id, "category": category, "priority": priority,
        "status": status, "edited_by": user,
        "edited_at": datetime.now().isoformat(timespec="seconds"),
    }])
    row.to_csv(CORRECTIONS, mode="a", header=not CORRECTIONS.exists(), index=False)
