"""Day 4 - Accept NEW tickets (form or CSV upload).

Every new ticket goes through the same checks as the sample data:
validate -> clean -> duplicate check. Accepted rows are appended to
data/incoming_tickets.csv. The dashboard classifies them when it loads.
"""
import io
import re
from datetime import date

import pandas as pd

from src import storage
from src.cleaner import clean_tickets
from src.ingest import REQUIRED_COLUMNS, validate_rows

CHANNELS = ["Email", "Web Form", "Chat", "Phone"]
MAX_MESSAGE_LEN = 2000
MAX_UPLOAD_ROWS = 500
UPLOAD_REQUIRED = ["customer_name", "customer_email", "message"]


def _known_ids():
    ids = set(pd.read_csv(storage.RAW, dtype=str)["ticket_id"].dropna())
    ids |= set(storage.load_incoming_raw().get("ticket_id", pd.Series(dtype=str)).dropna())
    return ids


def _next_ids(count):
    """Give out the next free ids: T049, T050, ... (numbers continue after the highest known id)."""
    numbers = [int(m.group(1)) for i in _known_ids() if (m := re.fullmatch(r"T(\d+)", i))]
    start = max(numbers, default=0) + 1
    return [f"T{n:03d}" for n in range(start, start + count)]


def _existing_pairs():
    view = storage.load_view()
    return set(zip(view["customer_email"].str.lower(), view["clean_message"]))


def add_tickets(raw):
    """Check and store a table of new tickets.

    raw needs columns customer_name, customer_email, message. Other columns
    (ticket_id, received_date, channel, status) are filled in if missing.
    Returns (number_added, rejected_table).
    """
    missing = [c for c in UPLOAD_REQUIRED if c not in raw.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    if raw.empty:
        raise ValueError("No tickets found.")
    if len(raw) > MAX_UPLOAD_ROWS:
        raise ValueError(f"Too many rows (max {MAX_UPLOAD_ROWS}).")

    raw = raw.copy().astype(object).where(raw.notna(), None)
    for col in REQUIRED_COLUMNS:
        if col not in raw.columns:
            raw[col] = None

    # fill defaults; never trust a ticket_id that already exists
    known = _known_ids()
    blank_id = raw["ticket_id"].isna() | (raw["ticket_id"].astype(str).str.strip() == "")
    fresh = iter(_next_ids(int(blank_id.sum())))
    raw["ticket_id"] = [next(fresh) if b else str(i).strip() for i, b in zip(raw["ticket_id"], blank_id)]
    raw["received_date"] = raw["received_date"].fillna(date.today().isoformat())
    raw["status"] = "New"                       # new tickets always start as New
    raw["channel"] = raw["channel"].fillna("Unknown")
    raw = raw[REQUIRED_COLUMNS]

    rejected = []
    too_long = raw["message"].fillna("").str.len() > MAX_MESSAGE_LEN
    r = raw[too_long].copy(); r["reject_reason"] = f"message longer than {MAX_MESSAGE_LEN} characters"
    rejected.append(r); raw = raw[~too_long]

    used = raw["ticket_id"].isin(known)
    r = raw[used].copy(); r["reject_reason"] = "ticket_id already exists"
    rejected.append(r); raw = raw[~used]

    valid, r1 = validate_rows(raw)
    rejected.append(r1)

    clean, r2 = clean_tickets(valid)
    rejected.append(r2[["ticket_id", "customer_email", "message", "reject_reason"]] if not r2.empty else r2)

    # duplicate of a ticket we already hold?
    pairs = _existing_pairs()
    is_dup = pd.Series([(e, m) in pairs for e, m in zip(clean["customer_email"], clean["clean_message"])],
                       index=clean.index, dtype=bool)
    r = clean[is_dup].copy(); r["reject_reason"] = "duplicate of an existing ticket"
    rejected.append(r[["ticket_id", "customer_email", "message", "reject_reason"]])
    accepted_ids = set(clean.loc[~is_dup, "ticket_id"])

    accepted = valid[valid["ticket_id"].isin(accepted_ids)][REQUIRED_COLUMNS]
    if not accepted.empty:
        accepted.to_csv(storage.INCOMING, mode="a", header=not storage.INCOMING.exists(), index=False)

    parts = [x[["ticket_id", "customer_email", "message", "reject_reason"]] for x in rejected if len(x)]
    rej = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(
        columns=["ticket_id", "customer_email", "message", "reject_reason"])
    return len(accepted), rej


def add_one(name, email, channel, message):
    """Add a single ticket from the form. Returns (ok, text)."""
    raw = pd.DataFrame([{"customer_name": name, "customer_email": email,
                         "channel": channel, "message": message}])
    added, rejected = add_tickets(raw)
    if added:
        return True, "Ticket added."
    return False, f"Not added: {rejected['reject_reason'].iloc[0]}"


def add_from_csv(file_bytes):
    """Add many tickets from an uploaded CSV. Returns (number_added, rejected_table)."""
    try:
        raw = pd.read_csv(io.BytesIO(file_bytes), dtype=str)
    except Exception as exc:
        raise ValueError(f"Could not read CSV: {exc}")
    return add_tickets(raw)
