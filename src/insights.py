"""Week 5 Day 4 - AI-generated management summary and recommended actions.

How it works: the summary is written by rules from the numbers that
analytics.py, root_cause.py and sla.py calculated. Every sentence comes
from a counted fact or a marked hypothesis, so nothing is invented.
No external AI API is used (no API key needed, no data leaves the computer).

The summary has four parts, as the assignment asks:
  1. What problems are increasing        (confirmed counts)
  2. What needs immediate attention      (confirmed counts, SLA rules)
  3. Possible reasons                    (confirmed notes + hypotheses, clearly marked)
  4. Recommended corrective actions      (suggestions for people to decide on)
"""
from src import analytics, root_cause, sla
from src.kb_ingest import KnowledgeBaseError, load_knowledge_base
from src.kb_search import KnowledgeBaseIndex

KB_MATCH_SCORE = 0.20     # same "Medium" threshold as the Week 4 draft replies
MAX_ISSUES = 3            # how many issues the summary talks about

CAVEAT = ("Generated automatically by rules from the ticket data. Confirmed facts are counted "
          "from tickets or written by agents in resolution notes. Hypotheses are possible "
          "causes only and must be checked by the technical team. Estimates are not "
          "guaranteed. Nothing was escalated, closed or changed automatically.")


def _kb_index():
    try:
        articles, _ = load_knowledge_base(analytics.DATA / "knowledge_base.csv")
        return KnowledgeBaseIndex(articles)
    except KnowledgeBaseError:
        return None


def kb_coverage(issue, df, index):
    """Is there a Week 4 help article for this issue? Returns (kb_id, title, score) or None."""
    if index is None:
        return None
    ids = issue["ticket_ids"].split(", ")
    text = " ".join(df.loc[df["ticket_id"].isin(ids), "description"].head(5))
    found = index.search(text)["results"]
    if found and found[0]["score"] >= KB_MATCH_SCORE:
        return found[0]["kb_id"], found[0]["title"], found[0]["score"]
    return None


def build_summary(df, as_of=sla.AS_OF, issues=None, escalations=None, data_issues=None):
    """Return a dict: increasing, attention, reasons, actions (lists of strings),
    caveat (string) and markdown (the whole summary as text)."""
    if df.empty:
        return {"increasing": [], "attention": [], "reasons": [], "actions": [],
                "caveat": CAVEAT, "markdown": "No tickets match these filters."}
    if issues is None:
        issues = root_cause.analyse_groups(root_cause.group_tickets(df))
    if escalations is None:
        escalations = sla.recommend_escalations(df)
    index = _kb_index()
    k = analytics.kpis(df)

    # ---- 1. increasing (confirmed)
    increasing = []
    for _, r in analytics.increasing_issues(df, as_of).head(4).iterrows():
        before = (f"{r['per_week_before']:.1f} per week in the 8 weeks before"
                  if r["per_week_before"] > 0 else "none in the 8 weeks before")
        increasing.append(f"{r['subcategory']} ({r['product']}): {int(r['recent_tickets'])} tickets in "
                          f"the last 4 complete weeks ({r['per_week_recent']:.1f} per week), {before}.")
    spikes = analytics.detect_spikes(df, as_of)
    overall = spikes[spikes["scope"] == "All tickets"]
    for _, s in overall.iterrows():
        increasing.append(f"Week of {s['week']:%d %b}: {s['tickets']} tickets in total, normal is about "
                          f"{s['baseline_per_week']:.0f} per week.")
    if not increasing:
        increasing.append("No problem type grew clearly in the last 4 weeks.")

    # ---- 2. immediate attention (confirmed)
    attention = []
    urgent = escalations[escalations["escalation"] == "Escalate to team lead now"]
    if len(urgent):
        attention.append(f"{len(urgent)} Critical/High ticket(s) are past their SLA: "
                         f"{', '.join(urgent['ticket_id'])}.")
    other_overdue = escalations[escalations["escalation"] == "Raise priority by one level"]
    if len(other_overdue):
        attention.append(f"{len(other_overdue)} Medium/Low ticket(s) are past their SLA: "
                         f"{', '.join(other_overdue['ticket_id'])}.")
    at_risk = escalations[escalations["sla_state"] == "At Risk"]
    if len(at_risk):
        attention.append(f"{len(at_risk)} ticket(s) will miss their SLA soon if nobody acts "
                         f"(75% of time used): {', '.join(at_risk['ticket_id'])}.")
    investigate = [i for i in issues if i["needs_investigation"]]
    for i in investigate[:MAX_ISSUES]:
        attention.append(f"{i['label']} needs technical investigation ({i['investigation_reason']}).")
    if not attention:
        attention.append("No overdue tickets and no recurring technical issue needs attention.")

    # ---- 3. possible reasons
    reasons = []
    for i in (investigate or issues)[:MAX_ISSUES]:
        for c in i["confirmed"]:
            if c.get("kind") == "agent_note":
                reasons.append(f"{i['label']}: CONFIRMED by agents in resolution notes - "
                               f"\"{c['note']}\" (tickets {c['ticket_ids']}).")
        for h in i["hypotheses"][:2]:
            reasons.append(f"{i['label']}: HYPOTHESIS (not confirmed) - {h['text']}")

    # ---- 4. recommended actions (suggestions only)
    actions = []
    if len(urgent):
        actions.append(f"Team leads should review the {len(urgent)} overdue Critical/High tickets "
                       f"today, starting with {urgent['ticket_id'].iloc[0]}.")
    for i in (investigate or issues)[:MAX_ISSUES]:
        kinds = {h["kind"]: h for h in i["hypotheses"]}
        product = i["products"].split(", ")[0]
        if any(c.get("kind") == "agent_note" for c in i["confirmed"]):
            actions.append(f"{i['label']}: check that the fix in the resolution notes reached all "
                           f"customers; {i['open']} ticket(s) of this issue are still open.")
        if "started_suddenly" in kinds:
            actions.append(f"{i['label']}: ask engineering to review changes made to {product} "
                           f"around {kinds['started_suddenly']['date']}.")
        if "reopened" in kinds:
            actions.append(f"{i['label']}: the usual workaround does not hold ({i['reopened']} "
                           f"reopened). Raise a bug for a permanent fix instead of repeating it.")
        if "month_end" in kinds:
            actions.append(f"{i['label']}: test {product} under heavy load before the next month end.")
        if "linked" in kinds:
            actions.append(f"{i['label']}: check together with '{kinds['linked']['other']}'; fixing "
                           f"one may reduce the other.")
    for i in issues[:5]:
        kb = kb_coverage(i, df, index)
        if kb is None:
            actions.append(f"No help article fits '{i['label']}' ({i['tickets']} tickets). "
                           f"Write one for the knowledge base so draft replies can use it.")
    if data_issues is not None and len(data_issues):
        bad = data_issues["ticket_id"].nunique()
        actions.append(f"Fix the data of {bad} ticket(s) with missing or inconsistent fields "
                       f"(see Data quality).")
    if not actions:
        actions.append("No corrective action suggested for this selection.")

    md = ["**What problems are increasing**"] + [f"- {x}" for x in increasing]
    md += ["", "**What needs immediate attention**"] + [f"- {x}" for x in attention]
    md += ["", "**Possible reasons**"] + [f"- {x}" for x in reasons or ["No recurring issue found."]]
    md += ["", "**Recommended corrective actions**"] + [f"- {x}" for x in actions]
    md += ["", f"_SLA compliance {k['sla_compliance_pct']}% · {k['overdue_tickets']} overdue · "
               f"{k['at_risk_tickets']} at risk · report date {as_of:%d %b %Y %H:%M}_", "",
           f"_{CAVEAT}_"]
    return {"increasing": increasing, "attention": attention, "reasons": reasons,
            "actions": actions, "caveat": CAVEAT, "markdown": "\n".join(md)}
