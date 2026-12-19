"""Week 5 Day 3 - SLA risk and escalation module.

SAMPLE SLA RULES (written down in docs/kpi_definitions.md):

  Priority   Must be resolved within
  Critical   4 hours
  High       24 hours
  Medium     72 hours  (3 days)
  Low        120 hours (5 days)

  * Hours are normal clock hours (24x7), counted from created_at.
  * A ticket that is still open is "At Risk" when 75% of its time is used,
    and "Overdue" when 100% is used.
  * A resolved ticket is "Met" or "Breached".
  * No priority, or bad dates -> "Unknown" (we do not guess).

"Today" is fixed to AS_OF so results are the same every time you run it.
The dashboard lets you change it.

This module only RECOMMENDS an escalation. It never changes a ticket.
"""
from datetime import datetime
import pandas as pd

SLA_HOURS = {"Critical": 4, "High": 24, "Medium": 72, "Low": 120}
AT_RISK_SHARE = 0.75
AS_OF = datetime(2026, 12, 15, 18, 0)
OPEN_STATUSES = ["Open", "In Progress", "Pending"]
CLOSED_STATUSES = ["Resolved", "Closed"]
LIKELY_BREACH_RATE = 0.40    # past breach rate of similar tickets that counts as "often"

STATE_ORDER = ["Overdue", "At Risk", "On Track", "Breached", "Met", "Unknown"]


def add_sla_columns(df, as_of=AS_OF):
    """Add target_hours, age_hours, hours_left, sla_due_at and sla_state.

    df needs: created_at, resolved_at (datetime or NaT), priority, status, date_ok.
    """
    df = df.copy()
    as_of = pd.Timestamp(as_of)
    df["target_hours"] = df["priority"].map(SLA_HOURS)
    df["sla_due_at"] = df["created_at"] + pd.to_timedelta(df["target_hours"], unit="h")

    is_open = df["status"].isin(OPEN_STATUSES)
    end = df["resolved_at"].where(~is_open, as_of)
    df["age_hours"] = ((end - df["created_at"]).dt.total_seconds() / 3600).round(1)
    df["hours_left"] = (df["target_hours"] - df["age_hours"]).where(is_open).round(1)

    states = []
    for _, r in df.iterrows():
        if (pd.isna(r["target_hours"]) or pd.isna(r["age_hours"]) or r["age_hours"] < 0
                or not r.get("date_ok", True)):
            states.append("Unknown")
        elif r["status"] in OPEN_STATUSES:
            used = r["age_hours"] / r["target_hours"]
            states.append("Overdue" if used > 1 else "At Risk" if used >= AT_RISK_SHARE else "On Track")
        elif r["status"] in CLOSED_STATUSES:
            states.append("Met" if r["age_hours"] <= r["target_hours"] else "Breached")
        else:
            states.append("Unknown")
    df["sla_state"] = states
    return df


def resolution_stats(df):
    """Past resolution times of closed tickets, by assigned team and priority.

    Returns columns: assigned_team, priority, tickets, median_hours, p90_hours, breach_rate.
    """
    done = df[df["sla_state"].isin(["Met", "Breached"])]
    if done.empty:
        return pd.DataFrame(columns=["assigned_team", "priority", "tickets", "median_hours",
                                     "p90_hours", "breach_rate"])
    g = done.groupby(["assigned_team", "priority"])
    out = pd.DataFrame({
        "tickets": g.size(),
        "median_hours": g["age_hours"].median().round(1),
        "p90_hours": g["age_hours"].quantile(0.9).round(1),
        "breach_rate": g["sla_state"].apply(lambda s: round((s == "Breached").mean(), 2)),
    }).reset_index()
    return out


def recommend_escalations(df):
    """For every OPEN ticket, add risk_score, escalation and escalation_reason.

    risk_score = share of SLA time used (+0.25 if the ticket was reopened).
    These are suggestions for a team lead. Nothing is changed automatically.
    """
    stats = resolution_stats(df).set_index(["assigned_team", "priority"])
    out = df[df["status"].isin(OPEN_STATUSES)].copy()
    scores, actions, reasons = [], [], []
    for _, r in out.iterrows():
        if r["sla_state"] == "Unknown":
            scores.append(0.0)
            actions.append("Check ticket data")
            reasons.append("priority or dates missing, SLA cannot be calculated")
            continue
        used = r["age_hours"] / r["target_hours"]
        score = used + (0.25 if r["reopen_count"] > 0 else 0)
        target = int(r["target_hours"])
        if used > 1:
            why = [f"{r['age_hours'] - target:.0f}h past the {target}h SLA"]
        else:
            why = [f"{used:.0%} of the {target}h SLA used"]
        if r["reopen_count"] > 0:
            why.append(f"reopened {int(r['reopen_count'])}x")

        past = stats.loc[(r["assigned_team"], r["priority"])] \
            if (r["assigned_team"], r["priority"]) in stats.index else None
        often_late = past is not None and past["tickets"] >= 3 and past["breach_rate"] >= LIKELY_BREACH_RATE

        if r["sla_state"] == "Overdue" and r["priority"] in ("Critical", "High"):
            action = "Escalate to team lead now"
        elif r["sla_state"] == "Overdue":
            action = "Raise priority by one level"
        elif r["sla_state"] == "At Risk":
            action = "Work on this next"
        elif often_late and used >= 0.5:
            action = "Watch: may miss SLA (estimate)"
            why.append(f"{past['breach_rate']:.0%} of past {r['priority']} tickets for "
                       f"{r['assigned_team']} missed SLA")
        else:
            action = "No action needed"
        if r["reopen_count"] > 0 and action in ("Work on this next", "No action needed"):
            action = "Assign senior agent (reopened)"
        scores.append(round(score, 2))
        actions.append(action)
        reasons.append("; ".join(why))
    out["risk_score"], out["escalation"], out["escalation_reason"] = scores, actions, reasons
    return out.sort_values("risk_score", ascending=False)
