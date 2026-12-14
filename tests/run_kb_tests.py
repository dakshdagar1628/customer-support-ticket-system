"""Week 4 Day 5 - Tests for the knowledge base and suggested-response module.

Run from project root:   python tests/run_kb_tests.py

Like the Week 3 runner, it copies the project to a temp folder first, so
your real data is never changed. It writes:
    tests/kb_test_results.csv     (one row per check)
    tests/kb_retrieval_results.csv (one row per test ticket: top 3 articles, draft status)
    tests/kb_test_results.json    (everything, plus summary numbers for the report)

The dashboard checks need Streamlit. If Streamlit is not installed they are
marked SKIPPED, the other checks still run.
"""
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="kb_test_"))
shutil.copytree(ROOT, TMP / "p", ignore=shutil.ignore_patterns(
    "__pycache__", ".ipynb_checkpoints", ".git", "corrections.csv", "incoming_tickets.csv",
    "response_reviews.csv", "tests", "notebooks", "screenshots"))
PROJ = TMP / "p"
os.chdir(PROJ)
os.environ["TICKET_DATA_DIR"] = str(PROJ / "data")
sys.path.insert(0, str(PROJ))

from src import kb_ingest, kb_search, responder, response_store, storage   # noqa: E402
from src.classifier import classify_ticket                                 # noqa: E402
from src.cleaner import clean_text                                         # noqa: E402

try:
    from streamlit.testing.v1 import AppTest                               # noqa: E402
except ImportError:
    AppTest = None

RESULTS = []


def check(tid, area, name, test_input, expected, fn, known=False):
    """Run one test. fn returns (actual_text, passed_bool)."""
    try:
        actual, ok = fn()
    except Exception as exc:                       # a crash is a failed test
        actual, ok = f"CRASH: {type(exc).__name__}: {exc}", False
    result = "PASS" if ok else ("KNOWN LIMIT" if known else "FAIL")
    RESULTS.append({"id": tid, "area": area, "test": name, "input": test_input,
                    "expected": expected, "actual": actual, "result": result})
    print(f"[{result}] {tid} {name}")


def skip(tid, area, name, why):
    RESULTS.append({"id": tid, "area": area, "test": name, "input": "", "expected": "",
                    "actual": why, "result": "SKIPPED"})
    print(f"[SKIPPED] {tid} {name} ({why})")


KB_CSV = "data/knowledge_base.csv"
ARTICLES, REJECTED = kb_ingest.load_knowledge_base(KB_CSV)
INDEX = kb_search.KnowledgeBaseIndex(ARTICLES)


def write_csv(name, rows, cols=None):
    cols = cols or kb_ingest.MANDATORY_FIELDS
    pd.DataFrame(rows, columns=cols).to_csv(name, index=False)
    return name


GOOD = {"kb_id": "KB900", "title": "Test article", "category": "Billing",
        "keywords": "test; sample", "content": "This is a valid test article with enough words.",
        "last_updated": "2026-11-01"}

# ============================================================ K. KNOWLEDGE BASE DATA
check("K01", "KB data", "At least 20 articles", KB_CSV, ">= 20 valid articles, 0 rejected",
      lambda: (f"{len(ARTICLES)} valid, {len(REJECTED)} rejected", len(ARTICLES) >= 20 and len(REJECTED) == 0))


def k2():
    active = ARTICLES[ARTICLES["status"] == "Active"]
    counts = active["category"].value_counts().to_dict()
    return str(counts), all(counts.get(c, 0) >= 3 for c in kb_ingest.KB_CATEGORIES)
check("K02", "KB data", "Every category covered", "active articles per category", ">= 3 per category", k2)


def k3():
    v, r = kb_ingest.load_knowledge_base("data/knowledge_base.json")
    return f"JSON: {len(v)} valid, same ids as CSV = {list(v['kb_id']) == list(ARTICLES['kb_id'])}", \
        len(v) == len(ARTICLES) and list(v["kb_id"]) == list(ARTICLES["kb_id"])
check("K03", "KB data", "JSON file gives same articles", "data/knowledge_base.json", "Same articles as CSV", k3)


def k4():
    bad = dict(GOOD, content="")
    v, r = kb_ingest.validate_articles(pd.DataFrame([GOOD, dict(bad, kb_id="KB901")]))
    return r["reject_reason"].tolist(), len(v) == 1 and "missing content" in r["reject_reason"].iloc[0]
check("K04", "KB data", "Missing mandatory field", "article with empty content", "Rejected: missing content", k4)


def k5():
    v, r = kb_ingest.validate_articles(pd.DataFrame([GOOD, GOOD]))
    return r["reject_reason"].tolist(), len(v) == 1 and "duplicate kb_id" in r["reject_reason"].iloc[0]
check("K05", "KB data", "Duplicate article id", "two rows KB900", "Second rejected", k5)


def k6():
    rows = [dict(GOOD, kb_id="KB902", last_updated="01/11/2026"),
            dict(GOOD, kb_id="KB903", category="Shipping"),
            dict(GOOD, kb_id="X1")]
    v, r = kb_ingest.validate_articles(pd.DataFrame(rows))
    return r["reject_reason"].tolist(), len(v) == 0 and len(r) == 3
check("K06", "KB data", "Bad date, category and id", "3 bad rows", "All 3 rejected with reasons", k6)


def k7():
    out = []
    for path, text in [("missing.csv", None), ("bad.json", "{not json"), ("kb.txt", "hello"),
                       ("nocol.csv", "kb_id,title\nKB1,x\n")]:
        if text is not None:
            Path(path).write_text(text)
        try:
            kb_ingest.load_knowledge_base(path); out.append("accepted")
        except kb_ingest.KnowledgeBaseError as e:
            out.append(str(e)[:45])
    return " | ".join(out), "accepted" not in out
check("K07", "KB data", "Bad files give clear errors", "missing file, broken JSON, .txt, missing columns",
      "4 clear errors", k7)


def k8():
    row = dict(GOOD, title="  <b>Reset</b>   password  ")
    v, _ = kb_ingest.validate_articles(pd.DataFrame([row]))
    return repr(v["title"].iloc[0]), v["title"].iloc[0] == "Reset password"
check("K08", "KB data", "Article text cleaned", "'  <b>Reset</b>   password  '", "'Reset password'", k8)

# ============================================================ S. SEARCH
check("S01", "Search", "Typo correction", "'acount lokced'", "account, lock (stemmed 'locked')",
      lambda: (str(INDEX.fix_typos(kb_search.raw_words("acount lokced"))[0]),
               INDEX.fix_typos(kb_search.raw_words("acount lokced"))[0] == ["account", "lock"]))


def s2():
    r = INDEX.search("")
    return f"results={len(r['results'])}", r["results"] == []
check("S02", "Search", "Empty ticket text", "''", "No results, no crash", s2)


def s3():
    ids = []
    for msg in ["refund not received money back", "forgot password reset link"]:
        r = INDEX.search(msg)
        ids += [a["kb_id"] for a in r["results"]]
    old = set(ARTICLES.loc[ARTICLES["status"] == "Outdated", "kb_id"])
    return f"result ids={ids}", not (set(ids) & old)
check("S03", "Search", "Outdated articles never returned", "queries that match KB029/KB030",
      "Only Active articles in results", s3)


def s4():
    r = INDEX.search("refund not received", "Billing")
    return f"outdated reported={[a['kb_id'] for a in r['outdated']]}", any(a["kb_id"] == "KB029" for a in r["outdated"])
check("S04", "Search", "Outdated match is reported", "'refund not received'", "KB029 listed as outdated", s4)


def s5():
    r = INDEX.search("chess tournament football weather cricket")
    return f"results={len(r['results'])}", r["results"] == []
check("S05", "Search", "No useful match", "unrelated words", "No results (below MIN_SCORE)", s5)

# ============================================================ T. TEST TICKETS (end to end)
TICKETS = pd.read_csv("data/kb_test_tickets.csv", dtype=str).fillna("")
ROWS = []
OUTDATED_TEXT = [a["content"] for _, a in ARTICLES.iterrows() if a["status"] == "Outdated"]
for _, t in TICKETS.iterrows():
    c = classify_ticket(clean_text(t["message"]))
    res = responder.generate_response({"message": t["message"], "customer_name": t["customer_name"],
                                       "category": c["suggested_category"],
                                       "priority": c["suggested_priority"]}, INDEX)
    top = [a["kb_id"] for a in res["articles"]]
    expected = [x for x in t["expected_kb_ids"].split(";") if x]
    ROWS.append({
        "test_id": t["test_id"], "case_type": t["case_type"], "message": t["message"],
        "category": c["suggested_category"], "priority": c["suggested_priority"],
        "expected_kb_ids": ";".join(expected),
        "top3": "; ".join(f"{a['kb_id']} ({a['score']})" for a in res["articles"]) or "none",
        "top1_correct": (bool(top) and top[0] in expected) if expected else (not res["sources"]),
        "expected_in_top3": all(e in top for e in expected) if expected else (not res["sources"]),
        "sources_used": ";".join(s["kb_id"] for s in res["sources"]) or "none",
        "confidence": res["confidence"], "expected_outcome": t["expected_outcome"],
        "status": res["status"], "outcome_correct": res["status"] == t["expected_outcome"],
        "unsupported": len(res["unsupported"]),
        "uses_outdated_text": any(o in res["draft"] for o in OUTDATED_TEXT),
        "review_reasons": " | ".join(res["review_reasons"]),
        "notes": " | ".join(res["notes"]),
        "draft": res["draft"],
    })
RET = pd.DataFrame(ROWS)
with_answer = RET[RET["expected_kb_ids"] != ""]
SUMMARY = {
    "test_tickets": len(RET),
    "tickets_with_known_article": len(with_answer),
    "top1_accuracy": round(with_answer["top1_correct"].mean(), 3),
    "top3_recall": round(with_answer["expected_in_top3"].mean(), 3),
    "no_answer_cases_handled": int(RET.loc[RET["expected_kb_ids"] == "", "expected_in_top3"].sum()),
    "no_answer_cases": int((RET["expected_kb_ids"] == "").sum()),
    "outcome_accuracy": round(RET["outcome_correct"].mean(), 3),
    "manual_review_cases": int((RET["status"] == responder.STATUS_REVIEW).sum()),
    "drafts_with_unsupported_statements": int((RET["unsupported"] > 0).sum()),
    "drafts_using_outdated_text": int(RET["uses_outdated_text"].sum()),
}

for _, r in RET.iterrows():
    check(f"T{r['test_id'][2:]}", "Test ticket", f"{r['test_id']} {r['case_type']}", r["message"],
          f"articles: {r['expected_kb_ids'] or 'none'}; {r['expected_outcome']}",
          lambda r=r: (f"top3: {r['top3']}; used: {r['sources_used']}; {r['status']} ({r['confidence']})",
                       bool(r["expected_in_top3"]) and bool(r["outcome_correct"]) and r["unsupported"] == 0))

# ============================================================ R. RESPONSE SAFETY
check("R01", "Response", "No unsupported statements in any draft", "all 20 drafts", "0 drafts flagged",
      lambda: (f"{SUMMARY['drafts_with_unsupported_statements']} flagged",
               SUMMARY["drafts_with_unsupported_statements"] == 0))
check("R02", "Response", "Outdated article text never used", "all 20 drafts",
      "No draft contains outdated text (e.g. '3 working days')",
      lambda: (f"{SUMMARY['drafts_using_outdated_text']} drafts use outdated text",
               SUMMARY["drafts_using_outdated_text"] == 0))


def r3():
    issues = responder.find_unsupported(
        "We will refund Rs. 500 within 2 days, guaranteed.",
        ["Refund requests are reviewed by the billing team."])
    return "; ".join(issues), len(issues) >= 4
check("R03", "Response", "Checker catches invented promises", "'We will refund Rs. 500 within 2 days, guaranteed.'",
      "number, money and promise words flagged", r3)


def r4():
    issues = responder.find_unsupported("The reset link is valid for 30 minutes.",
                                        ["The reset link is valid for 30 minutes."])
    return str(issues), issues == []
check("R04", "Response", "Checker allows facts from the source", "'valid for 30 minutes' (in KB015)", "Not flagged", r4)


def r5():
    res = responder.generate_response({"message": "Do you have an office in Singapore where I can visit for a demo of hardware printers?",
                                       "customer_name": "A B", "category": "Unclear", "priority": "Low"}, INDEX)
    return f"status={res['status']}, draft={res['draft']!r}", res["draft"] == "" and res["status"] == responder.STATUS_REVIEW
check("R05", "Response", "No source = no guess", "question the KB cannot answer", "Empty draft, Manual review", r5)


def r6():
    res = responder.generate_response({"message": "I forgot my password and need a reset link please",
                                       "customer_name": "Neha Jain", "category": "Account Access",
                                       "priority": "Medium"}, INDEX)
    return res["draft"][:60].replace("\n", " "), res["draft"].startswith("Hi Neha,") and "KB015" in [s["kb_id"] for s in res["sources"]]
check("R06", "Response", "Draft uses name and shows source", "forgot password ticket", "Starts 'Hi Neha,', source KB015", r6)

def r7():
    out = []
    for msg in ["I was charged twice, I will file a chargeback with my bank and report you",
                "Your support agent was very rude to me on the phone yesterday"]:
        res = responder.generate_response({"message": msg, "customer_name": "A B",
                                           "category": classify_ticket(clean_text(msg))["suggested_category"],
                                           "priority": "Medium"}, INDEX)
        out.append(res["status"])
    return str(out), out == [responder.STATUS_REVIEW] * 2
check("R07", "Response", "Chargeback / rude staff go to a human", "2 sensitive complaints", "Both Manual review", r7)

# ============================================================ V. REVIEW STORE
V = storage.load_view().set_index("ticket_id")
TID = V.index[0]
RES0 = responder.generate_response({"message": V.loc[TID, "message"], "customer_name": V.loc[TID, "customer_name"],
                                    "category": V.loc[TID, "category"], "priority": V.loc[TID, "priority"]}, INDEX)
USED0 = [x["kb_id"] for x in RES0["sources"]]
SRC0 = [a["content"] for a in RES0["articles"] if a["kb_id"] in USED0]


def v1():
    before = storage.load_view().set_index("ticket_id").loc[TID, "status"]
    response_store.save_review(TID, "Approved", RES0["draft"] or "Hi, test reply.", "", RES0, "support_exec", SRC0)
    last = response_store.latest_review(TID)
    after = storage.load_view().set_index("ticket_id").loc[TID, "status"]
    return f"{TID}: saved {last['decision']}, ticket status {before} -> {after}", \
        last["decision"] == "Approved" and before == after
check("V01", "Review", "Approve saves, ticket NOT closed", f"approve draft of {TID}",
      "Review saved; ticket status unchanged", v1)


def v2():
    msgs = []
    tries = [(TID, "Sent", "x", "fb"), ("T999", "Approved", "x", ""), (TID, "Approved", "", ""),
             (TID, "Needs Changes", "x", ""), (TID, "Escalated", "x", "f" * 600)]
    for tid, dec, draft, fb in tries:
        try:
            response_store.save_review(tid, dec, draft, fb, RES0, "support_exec", SRC0); msgs.append("accepted")
        except ValueError as e:
            msgs.append(str(e)[:40])
    return " | ".join(msgs), "accepted" not in msgs
check("V02", "Review", "Invalid reviews refused", "bad decision, unknown ticket, empty approve, no feedback, long feedback",
      "All 5 refused", v2)


def v3():
    bad = (RES0["draft"] or "Hi,") + "\nWe will refund you within 2 days."
    try:
        response_store.save_review(TID, "Approved", bad, "", RES0, "support_exec", SRC0)
        return "accepted", False
    except ValueError as e:
        return str(e)[:120], "unsupported" in str(e) or "do not support" in str(e)
check("V03", "Review", "Cannot approve an invented promise", "edited draft adds 'refund within 2 days'",
      "Approve refused", v3)


def v4():
    response_store.save_review(TID, "Escalated", "draft", "customer mentions legal action", RES0, "support_exec", SRC0)
    df = response_store.load_reviews()
    return f"{len(df)} rows; last={df.iloc[-1]['decision']}", len(df) == 2 and df.iloc[-1]["decision"] == "Escalated"
check("V04", "Review", "History kept (append only)", "save Approved then Escalated", "2 rows, latest Escalated", v4)


def v5():
    src = "".join(p.read_text(encoding="utf-8") for p in list(Path("src").glob("*.py")) + [Path("app.py")])
    found = re.findall(r"smtplib|sendmail|send_message|requests\.post|twilio|auto_close|\.reply\(", src)
    return f"forbidden calls found: {found}", not found
check("V05", "Review", "No auto-send or auto-close code", "scan all source files", "No email/reply/close calls", v5)

# ============================================================ U. DASHBOARD (needs streamlit)
if AppTest is None:
    for tid, name in [("U01", "Suggested response section loads"), ("U02", "Viewer cannot edit draft"),
                      ("U03", "Editor saves a review from the dashboard")]:
        skip(tid, "Dashboard", name, "streamlit not installed")
else:
    def errs(at): return [e.value for e in at.exception]

    def new_app(): return AppTest.from_file(str(PROJ / "app.py"), default_timeout=90).run()

    def login(at, u, p):
        at.text_input[0].set_value(u); at.text_input[1].set_value(p); at.button[0].click().run()

    def u1():
        at = new_app()
        heads = [h.value for h in at.subheader]
        return f"errors={errs(at)}, has section={'💬 Suggested response' in heads}", \
            not errs(at) and "💬 Suggested response" in heads
    check("U01", "Dashboard", "Suggested response section loads", "open app", "Section shown, no errors", u1)

    def u2():
        at = new_app(); login(at, "viewer", "View@2026")
        draft_boxes = [a for a in at.text_area if a.key and a.key.startswith("draft_")]
        ro = [a for a in at.text_area if a.key and a.key.startswith("view_draft_")]
        return f"editable={len(draft_boxes)}, read-only={len(ro)}", not draft_boxes and len(ro) == 1
    check("U02", "Dashboard", "Viewer cannot edit draft", "viewer login", "Read-only draft only", u2)

    def u3():
        at = new_app(); login(at, "support_exec", "Exec@2026")
        tid = [s for s in at.selectbox if s.label == "Choose a ticket"][0].value
        [r for r in at.radio if r.label == "Decision"][0].set_value("Escalated")
        [w for w in at.text_input if w.key and w.key.startswith("feedback_")][0].set_value("check with security team")
        [b for b in at.button if b.label == "Save review"][0].click().run()
        last = response_store.latest_review(tid)
        return f"{tid}: {last['decision'] if last else 'not saved'}, errors={errs(at)}", \
            bool(last) and last["decision"] == "Escalated" and not errs(at)
    check("U03", "Dashboard", "Editor saves a review from the dashboard", "escalate top ticket",
          "Saved as Escalated", u3)

# ============================================================ SAVE
df = pd.DataFrame(RESULTS)
out_dir = ROOT / "tests"
df.to_csv(out_dir / "kb_test_results.csv", index=False)
RET.to_csv(out_dir / "kb_retrieval_results.csv", index=False)
(out_dir / "kb_test_results.json").write_text(json.dumps(
    {"tests": RESULTS, "summary": SUMMARY, "tickets": ROWS}, indent=2, ensure_ascii=False, default=str),
    encoding="utf-8")
print("\nSummary:", json.dumps(SUMMARY, indent=2))
counts = df["result"].value_counts().to_dict()
print(f"{counts.get('PASS', 0)} PASS, {counts.get('FAIL', 0)} FAIL, {counts.get('SKIPPED', 0)} SKIPPED "
      f"(of {len(df)} tests)")
shutil.rmtree(TMP, ignore_errors=True)
