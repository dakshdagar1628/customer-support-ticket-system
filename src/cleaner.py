"""Day 2 - Text cleaning and clean-data pipeline.

Job: remove noise from messages, remove duplicates, fix dates and status,
save clean tickets in a structured CSV.
"""
import html
import re
from pathlib import Path
import pandas as pd

from src.ingest import load_tickets, validate_rows

# Signature / auto-text that is not part of the real complaint
NOISE_PATTERNS = [
    r"sent from my (iphone|ipad|android|phone|mobile)",
    r"get outlook for (ios|android)",
    r"(best |kind |warm )?regards,?",
]
VALID_STATUS = {"new": "New", "in progress": "In Progress", "resolved": "Resolved"}


def clean_text(text):
    """Turn messy message into simple lowercase text for matching.

    We do NOT remove stopwords ('not', 'cannot') because they change meaning.
    """
    if not isinstance(text, str):
        return ""
    text = html.unescape(text)                 # &amp; -> &
    text = re.sub(r"<[^>]+>", " ", text)       # remove html tags
    text = re.sub(r"https?://\S+", " ", text)  # remove links
    text = text.lower()
    for pat in NOISE_PATTERNS:                 # remove signatures
        text = re.sub(pat, " ", text)
    text = text.replace("'", "")               # can't -> cant
    text = re.sub(r"[^a-z0-9\s]", " ", text)   # remove symbols, emoji, !!!
    text = re.sub(r"\s+", " ", text).strip()   # fix extra spaces
    return text


def clean_tickets(df):
    """Clean a validated DataFrame. Returns (clean_df, rejected_df)."""
    df = df.copy()

    # keep original message (for dashboard), make clean copy (for classifier)
    df["message"] = df["message"].str.strip()
    df["clean_message"] = df["message"].apply(clean_text)

    # tidy other fields
    df["customer_email"] = df["customer_email"].str.strip().str.lower()
    df["customer_name"] = df["customer_name"].str.strip()
    df["channel"] = df["channel"].fillna("").str.strip().replace("", "Unknown")
    df["status"] = (df["status"].fillna("").str.strip().str.lower()
                    .map(VALID_STATUS).fillna("New"))

    # dates: bad or blank date -> keep ticket, flag it, do NOT invent a date
    df["received_date"] = pd.to_datetime(df["received_date"], errors="coerce")
    df["data_issue"] = ""
    df.loc[df["received_date"].isna(), "data_issue"] = "missing_date"

    rejected_parts = []

    # message became empty after cleaning (example: only ":) !!!")
    empty = df["clean_message"] == ""
    r = df[empty].copy()
    r["reject_reason"] = "empty after cleaning"
    rejected_parts.append(r)
    df = df[~empty]

    # duplicates: same customer + same cleaned message
    dup = df.duplicated(subset=["customer_email", "clean_message"], keep="first")
    r = df[dup].copy()
    r["reject_reason"] = "duplicate ticket"
    rejected_parts.append(r)
    df = df[~dup]

    rejected = pd.concat(rejected_parts) if rejected_parts else pd.DataFrame()
    cols = ["ticket_id", "received_date", "customer_name", "customer_email",
            "channel", "message", "clean_message", "status", "data_issue"]
    return df[cols].reset_index(drop=True), rejected


def prepare_data(raw_path, clean_path, rejected_path):
    """Full Day 2 pipeline: load -> validate -> clean -> save.

    Returns (clean_df, rejected_df, summary dict).
    """
    raw = load_tickets(raw_path)
    valid, rejected_1 = validate_rows(raw)
    clean, rejected_2 = clean_tickets(valid)

    rejected = pd.concat([rejected_1, rejected_2], ignore_index=True)
    keep = ["ticket_id", "customer_email", "message", "reject_reason"]
    rejected = rejected[keep] if not rejected.empty else rejected

    Path(clean_path).parent.mkdir(parents=True, exist_ok=True)
    clean.to_csv(clean_path, index=False)
    rejected.to_csv(rejected_path, index=False)

    summary = {
        "rows_read": len(raw),
        "rows_clean": len(clean),
        "rows_rejected": len(rejected),
        "missing_date_flagged": int((clean["data_issue"] == "missing_date").sum()),
    }
    return clean, rejected, summary


if __name__ == "__main__":
    base = Path(__file__).resolve().parent.parent
    _, _, s = prepare_data(base / "data" / "tickets.csv",
                           base / "data" / "clean_tickets.csv",
                           base / "data" / "rejected_tickets.csv")
    print(s)
