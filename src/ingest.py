"""Day 2 - Data ingestion.

Job: read tickets CSV, check file and columns, reject rows that cannot be used.
No text cleaning here. That is cleaner.py job.
"""
import re
from pathlib import Path
import pandas as pd

REQUIRED_COLUMNS = [
    "ticket_id", "received_date", "customer_name",
    "customer_email", "channel", "message", "status",
]


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class TicketDataError(Exception):
    """Raised when the CSV file is missing, empty, or has wrong columns."""


def load_tickets(path):
    """Read CSV into a DataFrame. Stop with clear error if file is bad."""
    path = Path(path)
    if not path.exists():
        raise TicketDataError(f"File not found: {path}")
    try:
        # dtype=str: keep everything as text, no surprise type change
        df = pd.read_csv(path, dtype=str)
    except pd.errors.EmptyDataError:
        raise TicketDataError(f"File is empty: {path}")

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise TicketDataError(f"Missing required columns: {missing}")
    if df.empty:
        raise TicketDataError("File has headers but no tickets.")
    return df


def validate_rows(df):
    """Split rows into (valid, rejected). Rejected get a 'reject_reason'."""
    df = df.copy()
    reasons = pd.Series("", index=df.index)

    # rule 1: ticket_id must exist
    no_id = df["ticket_id"].isna() | (df["ticket_id"].str.strip() == "")
    reasons[no_id] = "missing ticket_id"

    # rule 2: ticket_id must be unique (keep first one)
    dup_id = df["ticket_id"].duplicated(keep="first") & ~no_id
    reasons[dup_id & (reasons == "")] = "duplicate ticket_id"

    def blank(col):
        return df[col].isna() | (df[col].astype(str).str.strip() == "")

    def flag(mask, text):
        reasons[mask & (reasons == "")] = text      # first problem wins

    # rule 3: message, name and email must not be blank
    flag(blank("message"), "blank message")
    flag(blank("customer_name"), "missing customer_name")
    flag(blank("customer_email"), "missing customer_email")

    # rule 4: email must look like an email
    bad_email = ~df["customer_email"].fillna("").str.strip().str.match(EMAIL_RE)
    flag(bad_email, "invalid customer_email")

    rejected = df[reasons != ""].copy()
    rejected["reject_reason"] = reasons[reasons != ""]
    valid = df[reasons == ""].copy()
    return valid, rejected
