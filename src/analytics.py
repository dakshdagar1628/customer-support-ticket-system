"""Week 5 Day 2 - Ticket analytics: load history, KPIs, trends, patterns.

Input : data/historical_tickets.csv
Output: pandas tables used by the management dashboard and the tests.

Everything here is plain counting with pandas, so the numbers are facts
from the data ("confirmed"). Guesses about causes live in root_cause.py.
"""
import os
from pathlib import Path

import pandas as pd

from src.sla import AS_OF, CLOSED_STATUSES, OPEN_STATUSES, SLA_HOURS, add_sla_columns
from src.text_tools import cosine, tfidf_vectors

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("TICKET_DATA_DIR", BASE / "data"))
HISTORY = DATA / "historical_tickets.csv"

REQUIRED = ["ticket_id", "customer_id", "category", "subcategory", "product", "priority",
            "created_at", "resolved_at", "status", "assigned_team", "description",
            "resolution_details", "reopen_count", "sla_status"]
CATEGORIES = ["Technical Issue", "Billing", "Account Access", "Product/Service Query",
              "General Feedback"]
STATUSES = OPEN_STATUSES + CLOSED_STATUSES
DATE_FORMAT = "%Y-%m-%d %H:%M"

# spike rules (baseline = average of up to 8 complete weeks before, at least 4 needed)
#   all tickets   : week has >= 1.5x the baseline AND at least 6 tickets more
#   one subcategory: week has >= 3 tickets AND >= 3x its baseline (baseline at least 0.5)
BASELINE_WEEKS = 8
SPIKE_RATIO = 1.5
SPIKE_MIN_EXTRA = 6
SUB_SPIKE_RATIO = 3
SUB_SPIKE_MIN = 3
# "increasing" rule for a subcategory: last 4 weeks vs the 8 weeks before
RECENT_WEEKS = 4
DUPLICATE_DAYS = 7
DUPLICATE_SIMILARITY = 0.5


class HistoryError(Exception):
    """File missing, empty or without the needed columns."""


# ============================================================ LOAD + CHECK
def load_history(path=HISTORY, as_of=AS_OF):
    """Read and check the ticket history.

    Returns (tickets, rejected, issues):
      tickets  : usable rows with parsed dates and SLA columns
      rejected : rows we could not use (repeated id, no valid created date)
      issues   : one row per data problem found (ticket_id, problem, what we did)
    """
    path = Path(path)
    if not path.exists():
        raise HistoryError(f"File not found: {path}")
    try:
        raw = pd.read_csv(path, dtype=str).fillna("")
    except pd.errors.EmptyDataError:
        raise HistoryError(f"File is empty: {path}")
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        raise HistoryError(f"Missing columns: {missing}")
    if raw.empty:
        raise HistoryError("File has no tickets.")
    return check_history(raw, as_of)


def check_history(raw, as_of=AS_OF):
    """Clean and flag rows. See load_history for the return values."""
    df = raw.copy()
    for c in df.columns:
        df[c] = df[c].astype(str).str.strip()
    issues = []

    def note(tid, problem, action):
        issues.append({"ticket_id": tid, "problem": problem, "what_we_did": action})

    # 1. repeated ticket id -> keep the first one only
    dup = df["ticket_id"].duplicated(keep="first")
    for tid in df.loc[dup, "ticket_id"]:
        note(tid, "repeated ticket_id", "second copy rejected")
    rejected = df[dup].assign(reject_reason="repeated ticket_id")
    df = df[~dup]

    # 2. dates
    df["created_at"] = pd.to_datetime(df["created_at"], format=DATE_FORMAT, errors="coerce")
    df["resolved_at"] = pd.to_datetime(df["resolved_at"], format=DATE_FORMAT, errors="coerce")
    bad_created = df["created_at"].isna()
    for tid in df.loc[bad_created, "ticket_id"]:
        note(tid, "missing or invalid created_at", "rejected")
    rejected = pd.concat([rejected, df[bad_created].assign(reject_reason="invalid created_at")])
    df = df[~bad_created].copy()

    df["date_ok"] = True
    df["data_issue"] = ""

    def flag(mask, problem, action):
        for tid in df.loc[mask, "ticket_id"]:
            note(tid, problem, action)
        df.loc[mask, "data_issue"] = (df.loc[mask, "data_issue"] + "; " + problem).str.strip("; ")

    future = df["created_at"] > pd.Timestamp(as_of)
    flag(future, "created after the report date", "SLA marked Unknown")
    df.loc[future, "date_ok"] = False

    before = df["resolved_at"].notna() & (df["resolved_at"] < df["created_at"])
    flag(before, "resolved before created", "resolution time and SLA marked Unknown")
    df.loc[before, ["date_ok", "resolved_at"]] = [False, pd.NaT]

    closed_no_date = df["status"].isin(CLOSED_STATUSES) & df["resolved_at"].isna() & ~before
    flag(closed_no_date, "closed without resolved date", "resolution time and SLA marked Unknown")
    df.loc[closed_no_date, "date_ok"] = False

    # 3. values outside the allowed lists
    bad_pri = ~df["priority"].isin(SLA_HOURS)
    flag(bad_pri, "missing or invalid priority", "priority set to Unknown, SLA marked Unknown")
    df.loc[bad_pri, "priority"] = "Unknown"

    bad_cat = ~df["category"].isin(CATEGORIES)
    for tid, cat in df.loc[bad_cat, ["ticket_id", "category"]].values:
        note(tid, f"unknown category '{cat}'", "category set to Unclear")
    df.loc[bad_cat, "data_issue"] = (df.loc[bad_cat, "data_issue"] + "; unknown category").str.strip("; ")
    df.loc[bad_cat, "category"] = "Unclear"

    bad_status = ~df["status"].isin(STATUSES)
    flag(bad_status, "unknown status", "kept, not counted as open or closed")

    blank = df["description"] == ""
    flag(blank, "blank description", "kept in counts, left out of text grouping")

    df["reopen_count"] = pd.to_numeric(df["reopen_count"], errors="coerce").fillna(0).astype(int)

    # 4. SLA columns + compare with the SLA status written in the file
    df = add_sla_columns(df, as_of)
    recorded = df["sla_status"].isin(["Met", "Breached"])
    differs = recorded & (df["sla_status"] != df["sla_state"])
    for tid, rec, calc in df.loc[differs, ["ticket_id", "sla_status", "sla_state"]].values:
        note(tid, f"recorded SLA status '{rec}' differs from rule result '{calc}'",
             "rule result used")

    df["week"] = df["created_at"].dt.to_period("W-SUN").dt.start_time
    df["month"] = df["created_at"].dt.to_period("M").dt.start_time
    df["day"] = df["created_at"].dt.normalize()
    return df.reset_index(drop=True), rejected.reset_index(drop=True), pd.DataFrame(
        issues, columns=["ticket_id", "problem", "what_we_did"])


# ============================================================ FILTERS
def apply_filters(df, start=None, end=None, categories=None, priorities=None,
                  products=None, teams=None):
    """Filter by created date range and lists. None or empty list = no filter."""
    out = df
    if start is not None:
        out = out[out["created_at"] >= pd.Timestamp(start)]
    if end is not None:
        out = out[out["created_at"] < pd.Timestamp(end) + pd.Timedelta(days=1)]
    for col, values in [("category", categories), ("priority", priorities),
                        ("product", products), ("assigned_team", teams)]:
        if values:
            out = out[out[col].isin(values)]
    return out


# ============================================================ KPIs
def kpis(df):
    """Main numbers for the dashboard. Definitions: docs/kpi_definitions.md"""
    total = len(df)
    closed = df[df["status"].isin(CLOSED_STATUSES)]
    timed = closed[closed["date_ok"] & closed["age_hours"].notna()]
    sla_done = df["sla_state"].isin(["Met", "Breached"])
    met = (df["sla_state"] == "Met").sum()
    return {
        "total_tickets": total,
        "open_tickets": int(df["status"].isin(["Open", "In Progress"]).sum()),
        "pending_tickets": int((df["status"] == "Pending").sum()),
        "closed_tickets": len(closed),
        "avg_resolution_hours": round(timed["age_hours"].mean(), 1) if len(timed) else None,
        "median_resolution_hours": round(timed["age_hours"].median(), 1) if len(timed) else None,
        "sla_compliance_pct": round(100 * met / sla_done.sum(), 1) if sla_done.sum() else None,
        "reopened_pct": round(100 * (df["reopen_count"] > 0).mean(), 1) if total else None,
        "overdue_tickets": int((df["sla_state"] == "Overdue").sum()),
        "at_risk_tickets": int((df["sla_state"] == "At Risk").sum()),
        "unknown_sla_tickets": int((df["sla_state"] == "Unknown").sum()),
    }


# ============================================================ VOLUME + TRENDS
def volume_by(df, column):
    """Ticket count per value of a column, biggest first."""
    return df.groupby(column).size().sort_values(ascending=False).rename("tickets").reset_index()


def trend(df, period="week"):
    """Tickets per day / week / month. Missing periods are filled with 0."""
    col = {"day": "day", "week": "week", "month": "month"}[period]
    if df.empty:
        return pd.DataFrame(columns=[col, "tickets"])
    counts = df.groupby(col).size()
    freq = {"day": "D", "week": "W-MON", "month": "MS"}[period]
    full = pd.date_range(counts.index.min(), counts.index.max(), freq=freq)
    return counts.reindex(full, fill_value=0).rename("tickets").rename_axis(col).reset_index()


def complete_weeks(df, as_of=AS_OF):
    """Weekly counts without the last, unfinished week."""
    weekly = trend(df, "week")
    week_now = pd.Timestamp(as_of).to_period("W-SUN").start_time
    return weekly[weekly["week"] < week_now]


def _weekly_spikes(weekly, ratio, min_extra=0, min_count=0, min_base=0.0):
    """Return the rows of a weekly table that break the spike rule."""
    rows = []
    for i in range(4, len(weekly)):
        base = max(weekly["tickets"].iloc[max(0, i - BASELINE_WEEKS):i].mean(), min_base)
        count = weekly["tickets"].iloc[i]
        if count >= ratio * base and count - base >= min_extra and count >= min_count:
            rows.append((weekly["week"].iloc[i], int(count), round(base, 1)))
    return rows


def detect_spikes(df, as_of=AS_OF):
    """Weeks with an unusual jump in ticket volume (rules at the top of the file).

    Checks all tickets together and every subcategory on its own.
    """
    rows = []
    weeks = complete_weeks(df, as_of)["week"]
    if len(weeks) == 0:
        return pd.DataFrame(columns=["scope", "week", "tickets", "baseline_per_week", "ticket_ids"])
    overall = complete_weeks(df, as_of).reset_index(drop=True)
    for week, count, base in _weekly_spikes(overall, SPIKE_RATIO, min_extra=SPIKE_MIN_EXTRA):
        ids = df.loc[df["week"] == week, "ticket_id"].tolist()
        rows.append({"scope": "All tickets", "week": week, "tickets": count,
                     "baseline_per_week": base, "ticket_ids": ", ".join(ids)})
    for sub, part in df.groupby("subcategory"):
        counts = part.groupby("week").size().reindex(weeks, fill_value=0)
        weekly = counts.rename("tickets").rename_axis("week").reset_index()
        for week, count, base in _weekly_spikes(weekly, SUB_SPIKE_RATIO, min_count=SUB_SPIKE_MIN,
                                                min_base=0.5):
            ids = part.loc[part["week"] == week, "ticket_id"].tolist()
            rows.append({"scope": f"Subcategory: {sub}", "week": week, "tickets": count,
                         "baseline_per_week": base, "ticket_ids": ", ".join(ids)})
    return pd.DataFrame(rows, columns=["scope", "week", "tickets", "baseline_per_week", "ticket_ids"])


def increasing_issues(df, as_of=AS_OF, min_recent=4):
    """Subcategories with more tickets per week in the last 4 complete weeks than before.

    growth = (tickets per week, last 4 weeks) / (tickets per week, 8 weeks before)
    """
    week_now = pd.Timestamp(as_of).to_period("W-SUN").start_time
    recent_start = week_now - pd.Timedelta(weeks=RECENT_WEEKS)
    before_start = recent_start - pd.Timedelta(weeks=2 * RECENT_WEEKS)
    recent = df[(df["week"] >= recent_start) & (df["week"] < week_now)]
    before = df[(df["week"] >= before_start) & (df["week"] < recent_start)]
    r = recent.groupby(["subcategory", "product"]).size() / RECENT_WEEKS
    b = before.groupby(["subcategory", "product"]).size() / (2 * RECENT_WEEKS)
    out = pd.DataFrame({"per_week_recent": r, "per_week_before": b}).fillna(0)
    out["recent_tickets"] = (out["per_week_recent"] * RECENT_WEEKS).round().astype(int)
    out = out[out["recent_tickets"] >= min_recent]
    out["growth"] = (out["per_week_recent"] / out["per_week_before"].replace(0, float("nan"))).round(1)
    out = out[(out["per_week_before"] == 0) | (out["growth"] >= 1.5)]
    return out.reset_index().sort_values("recent_tickets", ascending=False)


def recurring_complaints(df, min_customers=3):
    """Subcategories reported by at least 3 different customers."""
    g = df.groupby(["category", "subcategory", "product"])
    out = pd.DataFrame({"tickets": g.size(), "customers": g["customer_id"].nunique(),
                        "open": g["status"].apply(lambda s: s.isin(OPEN_STATUSES).sum()),
                        "reopened": g["reopen_count"].apply(lambda s: (s > 0).sum())})
    out = out[out["customers"] >= min_customers]
    return out.reset_index().sort_values("tickets", ascending=False)


def reopened_tickets(df):
    return df[df["reopen_count"] > 0].sort_values("reopen_count", ascending=False)


def find_duplicates(df, days=DUPLICATE_DAYS, min_similarity=DUPLICATE_SIMILARITY):
    """Same customer, similar description, within 7 days -> likely duplicate."""
    texts = df[df["description"] != ""]
    vectors = dict(zip(texts["ticket_id"], tfidf_vectors(texts["description"].tolist())))
    rows = []
    for _, group in texts.sort_values("created_at").groupby("customer_id"):
        recs = group.to_dict("records")
        for i in range(len(recs)):
            for j in range(i + 1, len(recs)):
                a, b = recs[i], recs[j]
                gap = (b["created_at"] - a["created_at"]).total_seconds() / 86400
                if gap > days:
                    continue
                sim = cosine(vectors[a["ticket_id"]], vectors[b["ticket_id"]])
                if sim >= min_similarity:
                    rows.append({"ticket_id": b["ticket_id"], "duplicate_of": a["ticket_id"],
                                 "customer_id": a["customer_id"], "days_apart": round(gap, 1),
                                 "similarity": round(sim, 2)})
    return pd.DataFrame(rows, columns=["ticket_id", "duplicate_of", "customer_id",
                                       "days_apart", "similarity"])
