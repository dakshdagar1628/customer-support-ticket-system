"""Week 5 Day 4 - Management dashboard (second page of the Streamlit app).

Run the app as before:   streamlit run app.py
Streamlit shows this page in the sidebar menu ("Management Dashboard").

It reads data/historical_tickets.csv, shows KPIs, trends, recurring issues,
possible root causes, SLA risks and an AI-generated management summary.
This page only READS data. It never escalates, closes or changes a ticket.
"""
import sys
from datetime import datetime, time
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # so "src" can be imported
from src import analytics, insights, root_cause, sla  # noqa: E402

st.set_page_config(page_title="Management Dashboard", page_icon="📊", layout="wide")
st.title("📊 Support Analytics - Management Dashboard")


@st.cache_data
def load(file_time, as_of):
    """Load and check the history once. file_time makes it reload when the CSV changes."""
    return analytics.load_history(analytics.HISTORY, as_of)


# ---------------------------------------------------------------- sidebar: report date + filters
with st.sidebar:
    st.header("Report settings")
    report_day = st.date_input("Report date ('today')", sla.AS_OF.date(),
                               help="SLA age and overdue status are counted up to this date, 18:00.")
    as_of = datetime.combine(report_day, time(18, 0))

try:
    file_time = analytics.HISTORY.stat().st_mtime if analytics.HISTORY.exists() else 0
    tickets, rejected, data_issues = load(file_time, as_of)
except analytics.HistoryError as exc:
    st.error(f"Could not load the ticket history: {exc}")
    st.stop()

st.caption(f"{len(tickets)} historical tickets · report date {as_of:%d %b %Y %H:%M} · "
           "Suggestions only: nothing is escalated, closed or changed automatically.")

with st.sidebar:
    st.header("Filters")
    first, last = tickets["created_at"].min().date(), tickets["created_at"].max().date()
    picked = st.date_input("Created between", (first, last), min_value=first, max_value=last)
    start, end = (picked if isinstance(picked, (list, tuple)) and len(picked) == 2 else (first, last))
    f_cat = st.multiselect("Category", sorted(tickets["category"].unique()))
    f_pri = st.multiselect("Priority", [p for p in list(sla.SLA_HOURS) + ["Unknown"]
                                        if p in set(tickets["priority"])])
    f_prod = st.multiselect("Product", sorted(tickets["product"].unique()))
    f_team = st.multiselect("Assigned team", sorted(tickets["assigned_team"].unique()))
    st.caption("Empty filter = all values.")

view = analytics.apply_filters(tickets, start, end, f_cat, f_pri, f_prod, f_team)
if view.empty:
    st.info("No tickets match these filters.")
    st.stop()

# ---------------------------------------------------------------- KPIs
k = analytics.kpis(view)


def show(value, unit=""):
    return "n/a" if value is None else f"{value}{unit}"


r1 = st.columns(4)
r1[0].metric("Total tickets received", k["total_tickets"])
r1[1].metric("Open (Open + In Progress)", k["open_tickets"])
r1[2].metric("Pending (waiting on customer)", k["pending_tickets"])
r1[3].metric("Closed (Resolved + Closed)", k["closed_tickets"])
r2 = st.columns(4)
r2[0].metric("Average resolution time", show(k["avg_resolution_hours"], " h"),
             help=f"Median {show(k['median_resolution_hours'], ' h')}")
r2[1].metric("SLA compliance", show(k["sla_compliance_pct"], "%"),
             help="Closed tickets resolved within their SLA / all closed tickets with known SLA")
r2[2].metric("Reopened tickets", show(k["reopened_pct"], "%"))
r2[3].metric("Overdue / at risk (open)", f"{k['overdue_tickets']} / {k['at_risk_tickets']}")

# heavy work once per filter selection
grouped = root_cause.group_tickets(view)
issues = root_cause.analyse_groups(grouped)
escalations = sla.recommend_escalations(view)

tab_over, tab_issues, tab_sla, tab_ai, tab_data = st.tabs(
    ["Trends", "Recurring issues & root causes", "SLA risk & escalation",
     "AI management summary", "Data quality"])

# ---------------------------------------------------------------- trends
with tab_over:
    period = st.radio("Show tickets per", ["day", "week", "month"], index=1, horizontal=True)
    tr = analytics.trend(view, period)
    st.markdown(f"**Tickets per {period}**")
    st.line_chart(tr.set_index(tr.columns[0])["tickets"])

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Tickets by category**")
        st.bar_chart(analytics.volume_by(view, "category").set_index("category"))
    with c2:
        st.markdown("**Tickets by product / module**")
        st.bar_chart(analytics.volume_by(view, "product").set_index("product"))
    st.markdown("**Top 10 subcategories**")
    st.bar_chart(analytics.volume_by(view, "subcategory").head(10).set_index("subcategory"))

    st.markdown("**Unusual increases (spikes)**")
    spikes = analytics.detect_spikes(view, as_of)
    if spikes.empty:
        st.info("No unusual weekly increase found.")
    else:
        st.dataframe(spikes.assign(week=spikes["week"].dt.strftime("%Y-%m-%d")), hide_index=True)
    st.caption("Spike = week with at least 1.5x (all tickets) or 3x (one subcategory) the normal "
               "weekly count of the 8 weeks before.")

    st.markdown("**Problems growing in the last 4 weeks**")
    growing = analytics.increasing_issues(view, as_of)
    if growing.empty:
        st.info("Nothing grew clearly in the last 4 complete weeks.")
    else:
        st.dataframe(growing, hide_index=True)

# ---------------------------------------------------------------- recurring issues
with tab_issues:
    st.markdown("**Top 5 recurring issues** (groups of similar tickets)")
    if not issues:
        st.info("No group of 3 or more similar tickets in this selection.")
    else:
        st.dataframe(root_cause.issues_table(issues[:5]), hide_index=True)
        st.caption("✅ Confirmed = counted from tickets or written by an agent in the resolution "
                   "notes. 💡 Hypothesis = possible cause guessed from a pattern, not confirmed. "
                   "A person must check every hypothesis.")
        for i in issues[:10]:
            flag = " · 🔧 needs technical investigation" if i["needs_investigation"] else ""
            with st.expander(f"{i['group_id']} · {i['label']} · {i['tickets']} tickets{flag}"):
                for c in i["confirmed"]:
                    st.markdown(f"✅ **Confirmed:** {c['text']}  \n<small>Tickets: {c['ticket_ids']}</small>",
                                unsafe_allow_html=True)
                for h in i["hypotheses"]:
                    st.markdown(f"💡 **Hypothesis (not confirmed):** {h['text']}  \n"
                                f"<small>Tickets: {h['ticket_ids']}</small>", unsafe_allow_html=True)
                if not i["hypotheses"]:
                    st.write("No pattern strong enough for a hypothesis.")

    st.markdown("**Same complaint from many customers** (subcategory, 3+ customers)")
    st.dataframe(analytics.recurring_complaints(view), hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Likely duplicate tickets** (same customer, similar text, within 7 days)")
        dups = analytics.find_duplicates(view)
        if len(dups):
            st.dataframe(dups, hide_index=True)
        else:
            st.info("None found.")
    with c2:
        st.markdown("**Reopened tickets**")
        ro = analytics.reopened_tickets(view)
        if len(ro):
            st.dataframe(ro[["ticket_id", "subcategory", "product", "reopen_count", "status"]],
                         hide_index=True)
        else:
            st.info("None.")

# ---------------------------------------------------------------- SLA
with tab_sla:
    st.markdown("**Open tickets by SLA risk** (highest risk first)")
    if escalations.empty:
        st.info("No open tickets in this selection.")
    else:
        show_only = st.checkbox("Only overdue and at-risk tickets", value=True)
        esc = escalations[escalations["sla_state"].isin(["Overdue", "At Risk", "Unknown"])] \
            if show_only else escalations
        st.dataframe(pd.DataFrame({
            "Ticket": esc["ticket_id"], "Priority": esc["priority"], "Team": esc["assigned_team"],
            "Subcategory": esc["subcategory"], "Created": esc["created_at"].dt.strftime("%Y-%m-%d %H:%M"),
            "Age (h)": esc["age_hours"], "SLA (h)": esc["target_hours"], "SLA state": esc["sla_state"],
            "Risk score": esc["risk_score"], "Recommended action": esc["escalation"],
            "Why": esc["escalation_reason"],
        }), hide_index=True)
        st.caption("Recommended actions are suggestions for a team lead. The app does not "
                   "escalate or change any ticket.")

    st.markdown("**SLA state of all tickets in the selection**")
    st.bar_chart(view["sla_state"].value_counts().reindex(sla.STATE_ORDER).dropna())
    st.markdown("**Past resolution times** (closed tickets, hours)")
    st.dataframe(sla.resolution_stats(view), hide_index=True)
    st.markdown("**Sample SLA rules**")
    st.table(pd.DataFrame({"Priority": list(sla.SLA_HOURS),
                           "Resolve within (hours)": list(sla.SLA_HOURS.values())}))
    st.caption(f"At Risk = open and {sla.AT_RISK_SHARE:.0%} of the time used. Overdue = open and "
               "past the limit. Clock hours, 24x7, from created_at.")

# ---------------------------------------------------------------- AI summary
with tab_ai:
    summary = insights.build_summary(view, as_of, issues, escalations, data_issues)
    st.markdown(summary["markdown"])
    st.download_button("Download summary (Markdown)", summary["markdown"],
                       f"management_summary_{as_of:%Y%m%d}.md", "text/markdown")

# ---------------------------------------------------------------- data quality
with tab_data:
    st.markdown(f"**{len(data_issues)} data problem(s) found while loading**")
    if len(data_issues):
        st.dataframe(data_issues, hide_index=True)
    if len(rejected):
        st.warning(f"{len(rejected)} row(s) could not be used:")
        st.dataframe(rejected[["ticket_id", "reject_reason"]], hide_index=True)
    st.caption("Rows with problems are kept where possible and marked. SLA is 'Unknown' when "
               "priority or dates are missing; the system does not guess them.")
