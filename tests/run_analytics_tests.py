"""Week 5 Day 5 - Tests for the analytics, root cause, SLA and dashboard modules.

Run from project root:   python tests/run_analytics_tests.py

Like the Week 3 and Week 4 runners it copies the project to a temp folder
first, so real data is never changed. It writes:
    tests/analytics_test_results.csv   (one row per check)
    tests/analytics_test_results.json  (checks + summary numbers for the report)

Expected results come from data/analytics_expected_results.json (written by
hand from the planted scenarios) and data/history_answer_key.csv.
Dashboard checks need Streamlit; without it they are SKIPPED.
"""
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="analytics_test_"))
shutil.copytree(ROOT, TMP / "p", ignore=shutil.ignore_patterns(
    "__pycache__", ".ipynb_checkpoints", ".git", "corrections.csv", "incoming_tickets.csv",
    "response_reviews.csv", "tests", "notebooks", "screenshots"))
PROJ = TMP / "p"
os.chdir(PROJ)
os.environ["TICKET_DATA_DIR"] = str(PROJ / "data")
sys.path.insert(0, str(PROJ))

from src import analytics, insights, root_cause, sla   # noqa: E402

try:
    from streamlit.testing.v1 import AppTest            # noqa: E402
except ImportError:
    AppTest = None

RESULTS = []
SUMMARY = {}


def check(tid, area, name, test_input, expected, fn, known=False):
    """Run one test. fn returns (actual_text, passed_bool)."""
    try:
        actual, ok = fn()
    except Exception as exc:                       # a crash is a failed test
        actual, ok = f"CRASH: {type(exc).__name__}: {exc}", False
    result = "PASS" if ok else ("KNOWN LIMIT" if known else "FAIL")
    RESULTS.append({"id": tid, "area": area, "test": name, "input": test_input,
                    "expected": expected, "actual": str(actual), "result": result})
    print(f"[{result}] {tid} {name}")


def skip(tid, area, name, why):
    RESULTS.append({"id": tid, "area": area, "test": name, "input": "", "expected": "",
                    "actual": why, "result": "SKIPPED"})
    print(f"[SKIPPED] {tid} {name} ({why})")


EXP = json.loads(Path("data/analytics_expected_results.json").read_text(encoding="utf-8"))
KEY = pd.read_csv("data/history_answer_key.csv", dtype=str).fillna("").drop_duplicates("ticket_id")
T, REJ, ISSUES = analytics.load_history()
G = root_cause.group_tickets(T)
FOUND = root_cause.analyse_groups(G)
ESC = sla.recommend_escalations(T)
RAW = pd.read_csv("data/historical_tickets.csv", dtype=str).fillna("")


def planted_issue(group):
    """The found recurring issue that holds most tickets of a planted group."""
    ids = set(KEY.loc[KEY["group"] == group, "ticket_id"])
    best, best_n = None, 0
    for i in FOUND:
        n = len(ids & set(i["ticket_ids"].split(", ")))
        if n > best_n:
            best, best_n = i, n
    return best, best_n, len(ids)


# ============================================================ D. DATA
check("D01", "Data", "Dataset size", "historical_tickets.csv", "156 rows, 100-150+ usable",
      lambda: (f"{len(RAW)} rows, {len(T)} usable, {len(REJ)} rejected",
               len(RAW) == EXP["row_count"] and len(T) == EXP["usable_tickets"]))
check("D02", "Data", "All required columns", "column list", "ticket id, category, subcategory, product, "
      "priority, dates, status, team, resolution, SLA status",
      lambda: (str([c for c in analytics.REQUIRED if c not in RAW.columns]) + " missing",
               all(c in RAW.columns for c in analytics.REQUIRED)))
check("D03", "Data", "Repeated ticket id rejected", "H0061 appears twice", "second copy rejected",
      lambda: (REJ["ticket_id"].tolist(), REJ["ticket_id"].tolist() == EXP["rejected_ids"]))


def d4():
    found = {tid: "; ".join(ISSUES.loc[ISSUES["ticket_id"] == tid, "problem"]) for tid in EXP["data_issue_ids"]}
    ok = all(EXP["data_issue_ids"][t] in found[t] for t in found)
    return found, ok
check("D04", "Data", "Messy rows flagged", "5 planted messy rows", "each flagged with the right problem", d4)


def d5():
    v = T.set_index("ticket_id")
    states = {t: v.loc[t, "sla_state"] for t in ["H0151", "H0152", "H0153"]}
    return states, all(s == "Unknown" for s in states.values())
check("D05", "Data", "No SLA guess for bad rows", "missing priority, bad dates", "SLA Unknown", d5)


def d6():
    out = []
    for name, text in [("missing.csv", None), ("empty.csv", ""), ("cols.csv", "ticket_id,status\nH1,Open\n")]:
        if text is not None:
            Path(name).write_text(text)
        try:
            analytics.load_history(name); out.append("accepted")
        except analytics.HistoryError as e:
            out.append(str(e)[:35])
    return " | ".join(out), "accepted" not in out
check("D06", "Data", "Bad files give clear errors", "missing, empty, missing columns", "3 clear errors", d6)


def d8():
    raw = RAW.copy()
    raw.loc[0, "created_at"] = "15/09/2026"
    t, rej, iss = analytics.check_history(raw)
    return f"rejected={rej['ticket_id'].tolist()[-1:]}", raw.loc[0, "ticket_id"] in rej["ticket_id"].tolist()
check("D07", "Data", "Wrong date format rejected", "created_at '15/09/2026'", "row rejected, no crash", d8)

check("D08", "Data", "Recorded SLA status re-checked", "old tool wrote 'Met' for bad rows",
      "difference listed", lambda: (int(ISSUES["problem"].str.contains("differs").sum()),
                                    ISSUES["problem"].str.contains("differs").sum() >= 2))
check("D09", "Data", "Fictional data only", "customer emails", "all end in @example.com",
      lambda: (RAW["customer_email"].str.endswith("@example.com").mean(),
               RAW["customer_email"].str.endswith("@example.com").all()))

# ============================================================ T. TRENDS
k = analytics.kpis(T)
SUMMARY["kpis"] = {a: (float(b) if b is not None and not isinstance(b, int) else b) for a, b in k.items()}
check("T01", "Trends", "Counts add up", "open + pending + closed", "= total",
      lambda: (k, k["open_tickets"] + k["pending_tickets"] + k["closed_tickets"] == k["total_tickets"]))
check("T02", "Trends", "Category volume adds up", "volume_by(category)", "sum = total",
      lambda: (analytics.volume_by(T, "category")["tickets"].sum(),
               analytics.volume_by(T, "category")["tickets"].sum() == len(T)))


def t3():
    sums = {p: int(analytics.trend(T, p)["tickets"].sum()) for p in ["day", "week", "month"]}
    return sums, all(s == len(T) for s in sums.values())
check("T03", "Trends", "Daily, weekly, monthly trend", "trend(day/week/month)", "each sums to total", t3)


def t4():
    top = analytics.recurring_complaints(T)["subcategory"].head(3).tolist()
    return top, top == EXP["top3_recurring_subcategories"]
check("T04", "Trends", "Most frequent recurring complaints", "3+ customers", str(EXP["top3_recurring_subcategories"]), t4)


def t5():
    sp = analytics.detect_spikes(T)
    sub = sp[sp["scope"] == f"Subcategory: {EXP['spike_subcategory']}"]
    weeks = sub["week"].dt.strftime("%Y-%m-%d").tolist()
    return weeks, EXP["spike_weeks_from"] in weeks
check("T05", "Trends", "Spike in payment failures", "weekly spike rule", f"spike from {EXP['spike_weeks_from']}", t5)


def t6():
    sp = analytics.detect_spikes(T)
    noise = sp[sp["scope"].str.startswith("Subcategory") & ~sp["scope"].str.contains(
        "Payment failure|App crash|Duplicate charge|Slow loading")]
    return f"{len(sp)} spikes, {len(noise)} not from a planted scenario: {noise['scope'].tolist()}", len(noise) <= 1
check("T06", "Trends", "Few false spikes", "spikes outside planted scenarios", "at most 1", t6)


def t7():
    inc = analytics.increasing_issues(T)["subcategory"].tolist()
    return inc, set(inc) == set(EXP["increasing_subcategories"])
check("T07", "Trends", "Increasing problems", "last 4 weeks vs 8 before", str(EXP["increasing_subcategories"]), t7)


def t8():
    expect = int((RAW.drop_duplicates("ticket_id")["reopen_count"].astype(int) > 0).sum())
    return f"{len(analytics.reopened_tickets(T))} found, {expect} in file", len(analytics.reopened_tickets(T)) == expect
check("T08", "Trends", "Reopened tickets", "reopen_count > 0", "all found", t8)


def t9():
    d = analytics.find_duplicates(T)
    pairs = {(a, b) for a, b in zip(d["ticket_id"], d["duplicate_of"])}
    planted = {tuple(p) for p in EXP["planted_duplicates"]}
    extra = pairs - planted
    SUMMARY["duplicates"] = {"planted": len(planted), "found": len(planted & pairs), "extra": sorted(extra)}
    return f"planted found {len(planted & pairs)}/{len(planted)}, extra {sorted(extra)}", planted <= pairs
check("T09", "Trends", "Duplicate tickets", "same customer, similar text, 7 days", "3 planted pairs found", t9)

check("T10", "Trends", "Product with most requests", "volume_by(product)", "Payments or Web Dashboard on top",
      lambda: (analytics.volume_by(T, "product").head(2).values.tolist(),
               analytics.volume_by(T, "product")["product"].iloc[0] in ("Payments", "Web Dashboard")))

# ============================================================ R. ROOT CAUSE
coverage = {}
for g in sorted(KEY.loc[~KEY["group"].isin(["one_off", "messy"]), "group"].unique()):
    issue, n, size = planted_issue(g)
    purity = 0.0
    if issue:
        ids = issue["ticket_ids"].split(", ")
        purity = round(KEY[KEY["ticket_id"].isin(ids)]["group"].isin([g, "messy"]).mean(), 2)
    coverage[g] = {"found_together": n, "planted": size, "purity": purity,
                   "issue": issue["label"] if issue else ""}
SUMMARY["grouping"] = coverage
for n, (g, c) in enumerate(coverage.items(), start=1):
    ok = c["found_together"] / c["planted"] >= 0.8 and c["purity"] >= 0.8
    check(f"R{n:02d}", "Root cause", f"Group similar tickets: {g}", f"{c['planted']} planted tickets",
          ">= 80% in one group, >= 80% pure",
          lambda c=c, ok=ok: (f"{c['found_together']}/{c['planted']} together in '{c['issue']}', purity {c['purity']}", ok),
          known=g in ("double_charge", "slow_reports"))


def r_confirmed(group, word):
    issue, _, _ = planted_issue(group)
    notes = [c for c in issue["confirmed"] if c.get("kind") == "agent_note"]
    return (notes[0]["text"] if notes else "none"), bool(notes) and word.lower() in notes[0]["text"].lower()
check("R10", "Root cause", "Confirmed cause from resolution notes", "payment timeouts",
      "note about release 2.3", lambda: r_confirmed("payment_timeout", EXP["confirmed_causes"]["payment_timeout"]))
check("R11", "Root cause", "Confirmed bug from resolution notes", "invoice PDF", "BUG-1123",
      lambda: r_confirmed("invoice_pdf", EXP["confirmed_causes"]["invoice_pdf"]))


def r12():
    got = {}
    ok = True
    for g, kinds in EXP["expected_hypotheses"].items():
        issue, _, _ = planted_issue(g)
        have = [h["kind"] + (":" + h["word"] if h["kind"] == "common_word" else "") for h in issue["hypotheses"]]
        got[g] = have
        ok &= all(k in have for k in kinds)
    return got, ok
check("R12", "Root cause", "Expected hypotheses found", str(EXP["expected_hypotheses"]), "all present", r12)


def r13():
    """Every finding must be supported: listed tickets exist and really show the pattern."""
    by_id = T.set_index("ticket_id")
    bad = []
    for i in FOUND:
        for item in i["confirmed"] + i["hypotheses"]:
            ids = [x for x in re.findall(r"H\d{4}", item["ticket_ids"])]
            if not ids or any(x not in by_id.index for x in ids):
                bad.append((i["group_id"], item["text"][:40], "missing ids"))
                continue
            rows = by_id.loc[ids]
            kind = item.get("kind", "")
            if kind == "common_word":
                low = rows["description"].str.lower()
                for p, w in root_cause.SIGNAL_PHRASES.items():
                    low = low.str.replace(p, w, regex=False)
                ok = low.str.contains(re.escape(item["word"])).all()
            elif kind == "month_end":
                ok = ((rows["created_at"].dt.day >= 28) | (rows["created_at"].dt.day <= 1)).all()
            elif kind == "reopened":
                ok = (rows["reopen_count"] > 0).all()
            elif kind == "agent_note":
                ok = rows["resolution_details"].str.contains("|".join(root_cause.CONFIRM_PATTERNS),
                                                             case=False, regex=True).all()
            elif kind == "started_suddenly":
                span = (rows["created_at"].max() - rows["created_at"].min()).days
                ok = span < root_cause.SPIKE_WINDOW_DAYS
            else:
                ok = True
            if not ok:
                bad.append((i["group_id"], item["text"][:40], kind))
    total = sum(len(i["confirmed"]) + len(i["hypotheses"]) for i in FOUND)
    SUMMARY["evidence_checked"] = total
    return f"{total} findings checked, {len(bad)} not supported: {bad}", not bad
check("R13", "Root cause", "Every finding supported by ticket evidence", "all findings + ticket ids",
      "listed tickets exist and show the pattern", r13)


def r14():
    texts = [h["text"] for i in FOUND for h in i["hypotheses"]]
    strong = [t for t in texts if re.search(r"\b(definitely|certainly|guarantee|proves|is caused by)\b", t, re.I)]
    return f"{len(texts)} hypotheses, {len(strong)} with too-sure wording", not strong
check("R14", "Root cause", "Hypotheses not stated as facts", "hypothesis wording", "no 'definitely/proves/caused by'", r14)


def r15():
    need = sorted(g for g in coverage if planted_issue(g)[0] and planted_issue(g)[0]["needs_investigation"])
    return need, set(EXP["needs_investigation"]) <= set(need) and len(need) <= len(EXP["needs_investigation"]) + 1
check("R15", "Root cause", "Technical investigation flags", "needs_investigation", str(EXP["needs_investigation"]), r15)

# ============================================================ S. SLA
def s1():
    """Recalculate every SLA state with plain datetime, independent of sla.py."""
    as_of = datetime(2026, 12, 15, 18, 0)
    limits = EXP["sla_rules_hours"]
    diff = []
    for _, r in RAW.drop_duplicates("ticket_id").iterrows():
        try:
            c = datetime.strptime(r["created_at"], "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        if r["priority"] not in limits:
            mine = "Unknown"
        elif r["status"] in ("Open", "In Progress", "Pending"):
            used = (as_of - c).total_seconds() / 3600 / limits[r["priority"]]
            mine = "Overdue" if used > 1 else "At Risk" if used >= 0.75 else "On Track"
        elif r["resolved_at"]:
            d = datetime.strptime(r["resolved_at"], "%Y-%m-%d %H:%M")
            hours = (d - c).total_seconds() / 3600
            mine = "Unknown" if hours < 0 else ("Met" if hours <= limits[r["priority"]] else "Breached")
        else:
            mine = "Unknown"
        theirs = T.set_index("ticket_id").loc[r["ticket_id"], "sla_state"]
        if mine != theirs:
            diff.append((r["ticket_id"], mine, theirs))
    SUMMARY["sla_recalc_differences"] = len(diff)
    return f"{len(diff)} differences {diff[:5]}", not diff
check("S01", "SLA", "SLA states match hand calculation", "all 155 tickets", "0 differences", s1)


def s2():
    st_ = T.set_index("ticket_id").loc[EXP["at_risk_planted"], "sla_state"].to_dict()
    return st_, all(v == "At Risk" for v in st_.values())
check("S02", "SLA", "Planted near-deadline tickets", str(EXP["at_risk_planted"]), "all At Risk", s2)


def s3():
    bad = ESC[(ESC["sla_state"] == "Overdue") & ESC["priority"].isin(["Critical", "High"])
              & (ESC["escalation"] != "Escalate to team lead now")]
    return f"{len(bad)} overdue Critical/High without escalation", bad.empty
check("S03", "SLA", "Overdue Critical/High recommended for escalation", "escalation rules",
      "all 'Escalate to team lead now'", s3)


def s4():
    before = RAW.copy()
    sla.recommend_escalations(T)
    after = pd.read_csv("data/historical_tickets.csv", dtype=str).fillna("")
    return "file unchanged" if before.equals(after) else "file changed", before.equals(after)
check("S04", "SLA", "No automatic escalation or change", "run recommendations", "ticket file unchanged", s4)


def s5():
    early, _, _ = analytics.load_history(as_of=datetime(2026, 12, 1, 18, 0))
    a, b = analytics.kpis(early)["overdue_tickets"], k["overdue_tickets"]
    return f"overdue on 1 Dec: {a}, on 15 Dec: {b}", a != b
check("S05", "SLA", "Report date changes SLA results", "as_of 1 Dec vs 15 Dec", "different overdue counts", s5)


def s6():
    st_ = sla.resolution_stats(T)
    return f"{len(st_)} team/priority rows; max p90 {st_['p90_hours'].max()}h", len(st_) > 0 and (st_["median_hours"] > 0).all()
check("S06", "SLA", "Historical resolution times", "resolution_stats", "median and p90 per team and priority", s6)


def s7():
    guesses = ESC[ESC["escalation"].str.contains("may", case=False)]
    ok = guesses["escalation"].str.contains("estimate").all()
    sure = ESC["escalation"].str.contains("will breach|will miss", case=False).any()
    return f"{len(guesses)} 'may miss' recommendations, all say estimate: {ok}", ok and not sure
check("S07", "SLA", "Predictions labelled as estimates", "watch list", "wording says estimate", s7)

# ============================================================ F. FILTERS
def f1():
    v = analytics.apply_filters(T, categories=["Billing"])
    return f"{len(v)} rows, categories {v['category'].unique().tolist()}", set(v["category"]) == {"Billing"}
check("F01", "Filters", "Category filter", "Billing", "only Billing", f1)


def f2():
    v = analytics.apply_filters(T, start="2026-11-01", end="2026-11-30")
    return f"{len(v)} rows {v['created_at'].min():%Y-%m-%d} to {v['created_at'].max():%Y-%m-%d}", \
        v["created_at"].min() >= pd.Timestamp("2026-11-01") and v["created_at"].max() < pd.Timestamp("2026-12-01")
check("F02", "Filters", "Date range filter", "1-30 Nov", "only November", f2)


def f3():
    v = analytics.apply_filters(T, priorities=["High"], products=["Payments"], teams=["Tech Support"])
    ok = set(v["priority"]) <= {"High"} and set(v["product"]) <= {"Payments"} and set(v["assigned_team"]) <= {"Tech Support"}
    return f"{len(v)} rows", ok and len(v) > 0
check("F03", "Filters", "Priority + product + team together", "High, Payments, Tech Support", "only matching rows", f3)


def f4():
    v = analytics.apply_filters(T, categories=["General Feedback"], products=["Payments"])
    return f"{len(v)} rows, kpis total={analytics.kpis(v)['total_tickets']}, " \
           f"summary='{insights.build_summary(v)['markdown'][:30]}'", len(v) == 0
check("F04", "Filters", "Empty selection does not crash", "filter with no matches", "0 rows, no crash", f4)


def f5():
    v = analytics.apply_filters(T, categories=["Billing"])
    kv = analytics.kpis(v)
    return kv["total_tickets"], kv["total_tickets"] == (T["category"] == "Billing").sum()
check("F05", "Filters", "KPIs follow the filter", "Billing", "total = Billing count", f5)

# ============================================================ A. AI SUMMARY
SUM = insights.build_summary(T, data_issues=ISSUES)


def a1():
    parts = ["What problems are increasing", "What needs immediate attention", "Possible reasons",
             "Recommended corrective actions"]
    missing = [p for p in parts if p not in SUM["markdown"]]
    return f"missing {missing}", not missing
check("A01", "AI summary", "Summary has all 4 parts", "build_summary", "increasing, attention, reasons, actions", a1)


def a2():
    ids = set(re.findall(r"H\d{4}", SUM["markdown"]))
    unknown = ids - set(T["ticket_id"])
    return f"{len(ids)} ticket ids mentioned, {len(unknown)} unknown", not unknown
check("A02", "AI summary", "Only real ticket ids", "ids in summary", "all exist", a2)


def a3():
    hyp_lines = [r for r in SUM["reasons"] if "HYPOTHESIS" in r]
    conf = [r for r in SUM["reasons"] if "CONFIRMED" in r]
    return f"{len(conf)} confirmed, {len(hyp_lines)} hypothesis lines", \
        len(hyp_lines) > 0 and all("not confirmed" in r for r in hyp_lines)
check("A03", "AI summary", "Confirmed vs hypothesis marked", "reasons section", "every hypothesis says 'not confirmed'", a3)


def a4():
    strong = re.findall(r"\b(guarantee[ds]?|will definitely|certainly|100% sure)\b", SUM["markdown"].replace("not guaranteed", ""), re.I)
    return f"too-sure words: {strong}", not strong and "not guaranteed" in SUM["caveat"]
check("A04", "AI summary", "No guaranteed predictions", "summary wording", "no 'guaranteed', caveat present", a4)


def a5():
    hits = [a for a in SUM["actions"] if "Payment failure" in a]
    return hits[:2], len(hits) >= 1
check("A05", "AI summary", "Actions for the top problem", "Payment failure", "at least one action", a5)


def a6():
    numbers_ok = f"{k['overdue_tickets']} overdue" in SUM["markdown"] and f"{k['sla_compliance_pct']}%" in SUM["markdown"]
    return numbers_ok, numbers_ok
check("A06", "AI summary", "Numbers match the KPIs", "overdue, SLA %", "same as kpis()", a6)

# ============================================================ C. CODE SAFETY
def c1():
    new = ["src/analytics.py", "src/root_cause.py", "src/sla.py", "src/insights.py", "src/text_tools.py",
           "pages/2_Management_Dashboard.py"]
    src = "".join(Path(p).read_text(encoding="utf-8") for p in new)
    found = re.findall(r"to_csv|smtplib|sendmail|requests\.post|api_key|openai|anthropic", src, re.I)
    return f"found: {found}", not found
check("C01", "Safety", "New modules never write tickets, send mail or call APIs", "scan new files",
      "no to_csv / mail / API calls", c1)

# ============================================================ U. DASHBOARD
if AppTest is None:
    for tid, name in [("U01", "Dashboard page loads"), ("U02", "Category filter on dashboard"),
                      ("U03", "Old ticket page still loads")]:
        skip(tid, "Dashboard", name, "streamlit not installed")
else:
    def page(): return AppTest.from_file(str(PROJ / "pages" / "2_Management_Dashboard.py"), default_timeout=120).run()

    def u1():
        at = page()
        labels = [m.label for m in at.metric]
        return f"errors={[e.value for e in at.exception]}, metrics={len(labels)}", \
            not at.exception and "SLA compliance" in labels
    check("U01", "Dashboard", "Dashboard page loads", "open page", "no errors, KPI metrics shown", u1)

    def u2():
        at = page()
        [m for m in at.multiselect if m.label == "Category"][0].set_value(["Billing"]).run()
        total = [m for m in at.metric if m.label == "Total tickets received"][0].value
        return f"total={total}", int(total) == (T["category"] == "Billing").sum() and not at.exception
    check("U02", "Dashboard", "Category filter on dashboard", "Category = Billing", "total = Billing count", u2)

    def u3():
        at = AppTest.from_file(str(PROJ / "app.py"), default_timeout=120).run()
        return f"errors={[e.value for e in at.exception]}", not at.exception
    check("U03", "Dashboard", "Old ticket page still loads", "app.py", "no errors", u3)

# ============================================================ SAVE
df = pd.DataFrame(RESULTS)
out_dir = ROOT / "tests"
df.to_csv(out_dir / "analytics_test_results.csv", index=False)
(out_dir / "analytics_test_results.json").write_text(json.dumps(
    {"tests": RESULTS, "summary": SUMMARY}, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
counts = df["result"].value_counts().to_dict()
print(f"\n{counts.get('PASS', 0)} PASS, {counts.get('KNOWN LIMIT', 0)} KNOWN LIMIT, "
      f"{counts.get('FAIL', 0)} FAIL, {counts.get('SKIPPED', 0)} SKIPPED (of {len(df)} tests)")
shutil.rmtree(TMP, ignore_errors=True)
