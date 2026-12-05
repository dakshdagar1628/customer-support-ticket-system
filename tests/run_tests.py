"""Day 5 - Automatic test runner.

Run from project root:   python tests/run_tests.py

It copies the project to a temp folder (so your real data is never changed),
runs every test, prints PASS/FAIL, and writes:
    tests/test_results.csv   (one row per test)
    tests/test_results.json  (also has accuracy numbers, used for the report)
"""
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="ticket_test_"))
shutil.copytree(ROOT, TMP / "p", ignore=shutil.ignore_patterns(
    "__pycache__", ".ipynb_checkpoints", "corrections.csv", "incoming_tickets.csv", "tests"))
PROJ = TMP / "p"
os.chdir(PROJ)
sys.path.insert(0, str(PROJ))

from streamlit.testing.v1 import AppTest          # noqa: E402
from src import classifier, cleaner, ingest, intake, storage   # noqa: E402
from src.classifier import classify_dataframe, classify_ticket  # noqa: E402
from src.cleaner import clean_text                 # noqa: E402

RESULTS = []


def check(tid, area, name, test_input, expected, fn, known=False):
    """Run one test. fn returns (actual_text, passed_bool)."""
    try:
        actual, ok = fn()
    except Exception as exc:                       # a crash is a failed test
        actual, ok = f"CRASH: {type(exc).__name__}: {exc}", False
    RESULTS.append({"id": tid, "area": area, "test": name, "input": test_input,
                    "expected": expected, "actual": actual,
                    "result": "PASS" if ok else ("KNOWN LIMIT" if known else "FAIL")})
    print(f"[{'PASS' if ok else ('KNOWN' if known else 'FAIL')}] {tid} {name}")


def clean_row(tid):
    return pd.read_csv("data/clean_tickets.csv").set_index("ticket_id").loc[tid]


def classified(msg):
    return classify_ticket(clean_text(msg))


# ============================================================ A. DATA HANDLING
def d1():
    try: ingest.load_tickets("data/nope.csv"); return "no error", False
    except ingest.TicketDataError as e: return str(e), "not found" in str(e).lower()
check("D01", "Data", "Missing file", "data/nope.csv", "Clear error message", d1)

def d2():
    Path("empty.csv").write_text("")
    try: ingest.load_tickets("empty.csv"); return "no error", False
    except ingest.TicketDataError as e: return str(e), "empty" in str(e).lower()
check("D02", "Data", "Empty file", "empty .csv file", "Clear error message", d2)

def d3():
    Path("nocol.csv").write_text("ticket_id,message\nT1,hello\n")
    try: ingest.load_tickets("nocol.csv"); return "no error", False
    except ingest.TicketDataError as e: return str(e), "Missing required columns" in str(e)
check("D03", "Data", "Missing columns", "file with only 2 columns", "Error naming missing columns", d3)

def rej_reason(tid):
    r = pd.read_csv("data/rejected_tickets.csv").set_index("ticket_id")
    return r.loc[tid, "reject_reason"] if tid in r.index else "not rejected"

check("D04", "Data", "Blank message", "T044 (message empty)", "Rejected: blank message",
      lambda: (rej_reason("T044"), rej_reason("T044") == "blank message"))
check("D05", "Data", "Exact duplicate ticket", "T043 = copy of T011", "Rejected: duplicate",
      lambda: (rej_reason("T043"), rej_reason("T043") == "duplicate ticket"))
check("D06", "Data", "Missing received date", "T048 (date empty)", "Kept, flagged missing_date",
      lambda: (f"kept, data_issue={clean_row('T048')['data_issue']}", clean_row("T048")["data_issue"] == "missing_date"))
check("D07", "Data", "Signature noise removed", "T015 '...Sent from my iPhone'", "No 'iphone' in clean text",
      lambda: (clean_row("T015")["clean_message"], "iphone" not in clean_row("T015")["clean_message"]))
check("D08", "Data", "Symbols and spaces removed", "T042 '   Suggestion!!!  ... :)   '", "Plain lowercase text",
      lambda: (clean_row("T042")["clean_message"],
               clean_row("T042")["clean_message"] == "suggestion it would be helpful to have a tutorial video for new users"))

def raw_rows(**over):
    base = {"ticket_id": "TX", "received_date": "2026-11-01", "customer_name": "A B",
            "customer_email": "a.b@example.com", "channel": "Chat", "message": "valid message text"}
    base.update(over); return pd.DataFrame([base])

def d9():
    v, r = ingest.validate_rows(raw_rows(customer_email="not-an-email"))
    return r["reject_reason"].iloc[0] if len(r) else "accepted", len(r) == 1 and "email" in r["reject_reason"].iloc[0]
check("D09", "Data", "Invalid email", "email = 'not-an-email'", "Rejected: invalid email", d9)

def d10():
    v, r = ingest.validate_rows(raw_rows(customer_name=""))
    return r["reject_reason"].iloc[0] if len(r) else "accepted", len(r) == 1 and "name" in r["reject_reason"].iloc[0]
check("D10", "Data", "Missing customer name", "name = ''", "Rejected: missing name", d10)

def d11():
    two = pd.concat([raw_rows(), raw_rows(message="other text")], ignore_index=True)
    v, r = ingest.validate_rows(two)
    return (r["reject_reason"].iloc[0] if len(r) else "accepted"), len(r) == 1 and "ticket_id" in r["reject_reason"].iloc[0]
check("D11", "Data", "Repeated ticket id", "two rows with id TX", "Second one rejected", d11)

check("D12", "Data", "HTML and links removed", "'<b>Hello&nbsp;World</b> http://x.com'", "'hello world'",
      lambda: (repr(clean_text("<b>Hello&nbsp;World</b> http://x.com")), clean_text("<b>Hello&nbsp;World</b> http://x.com") == "hello world"))

def d13():
    df = pd.DataFrame([{"ticket_id": "TY", "received_date": "2026-11-01", "customer_name": "A",
                        "customer_email": "a@example.com", "channel": "Chat", "message": ":) !!!", "status": "New"}])
    clean, rej = cleaner.clean_tickets(df)
    return (rej["reject_reason"].iloc[0] if len(rej) else "accepted"), len(rej) == 1
check("D13", "Data", "Only symbols in message", "':) !!!'", "Rejected: empty after cleaning", d13)

# ============================================================ B. CLASSIFICATION
def c1():
    o = classified("cant loggin to my acount, pasword not wrking pls help")
    return f"{o['suggested_category']} / {o['suggested_priority']}", o["suggested_category"] == "Account Access" and o["suggested_priority"] == "Medium"
check("C01", "Classifier", "Spelling mistakes", "'cant loggin to my acount, pasword not wrking pls help'", "Account Access / Medium", c1)

def c2():
    o = classified("Not working. Please help.")
    return f"{o['suggested_category']}, review={o['needs_review']}", o["suggested_category"] == "Unclear" and o["needs_review"]
check("C02", "Classifier", "Unclear short message", "'Not working. Please help.'", "Unclear + manual review", c2)

def c3():
    o = classified("I was charged twice and also cannot log in to see my invoice.")
    return f"{o['suggested_category']}, review={o['needs_review']} ({o['review_type']})", o["suggested_category"] == "Billing" and o["needs_review"]
check("C03", "Classifier", "Mixed topics", "'charged twice and cannot log in'", "Billing (tie-break) + flagged", c3)

def c4():
    o = classified("Someone hacked my account and changed my password.")
    return f"{o['suggested_priority']}, review={o['review_type']}", o["suggested_priority"] == "Critical" and o["needs_review"]
check("C04", "Classifier", "Critical ticket goes to human", "'Someone hacked my account...'", "Critical + Urgent flag", c4)

def c5():
    o = classified("The dashboard loads slowly in the evening. Not urgent, whenever you can look at it.")
    return o["suggested_priority"], o["suggested_priority"] in ("Low", "Medium")
check("C05", "Classifier", "Calm wording", "'...Not urgent, whenever you can'", "Not High", c5)

def c6():
    o = classified("Can you tell me today whether the premium plan includes phone support?")
    return f"{o['suggested_category']} / {o['suggested_priority']}", o["suggested_category"] == "Product/Service Query" and o["suggested_priority"] != "High"
check("C06", "Classifier", "Question cannot be High", "'tell me today whether premium plan includes support'", "Query, not High", c6)

def c7():
    o = classify_ticket(None)
    return f"{o['suggested_category']}, review={o['needs_review']}", o["suggested_category"] == "Unclear" and o["needs_review"]
check("C07", "Classifier", "Empty input does not crash", "None", "Unclear + flagged", c7)

def c8():
    o = classified("error " * 2500)
    return f"{o['suggested_category']} (12,500 chars)", o["suggested_category"] == "Technical Issue"
check("C08", "Classifier", "Very long message", "'error ' x 2500", "No crash, Technical Issue", c8)

def c9():
    o = classified("URGENT!!! my payment failed but money was cut from my bank, need refund NOW")
    return f"{o['suggested_category']} / {o['suggested_priority']}", o["suggested_category"] == "Billing" and o["suggested_priority"] == "High"
check("C09", "Classifier", "Shouting and symbols", "'URGENT!!! my payment failed...'", "Billing / High", c9)

def c10():
    c = pd.read_csv("data/clean_tickets.csv")
    out = classify_dataframe(c)
    return f"{int((out['status'] == c['status']).sum())} of {len(c)} statuses unchanged", bool((out["status"] == c["status"]).all())
check("C10", "Classifier", "Never changes status (no auto-close)", "all 46 clean tickets", "All statuses unchanged", c10)

def c11():
    out = classify_dataframe(pd.read_csv("data/clean_tickets.csv"))
    n = int((out["reason"].str.len() > 20).sum())
    return f"{n} of {len(out)} have a reason", n == len(out)
check("C11", "Classifier", "Every ticket has a reason", "all 46 clean tickets", "Reason text for all", c11)

def c12():
    out = classify_dataframe(pd.read_csv("data/clean_tickets.csv"))
    bad = out[(out["suggested_priority"] == "Critical") & ~out["needs_review"]]
    return f"{len(bad)} Critical tickets without review flag", len(bad) == 0
check("C12", "Classifier", "All Critical are flagged", "all 46 clean tickets", "0 unflagged Critical", c12)

def c13():
    o = classified("my pasword reset link is not wrking")
    return f"{o['suggested_category']} / {o['suggested_priority']}", o["suggested_category"] == "Account Access"
check("C13", "Classifier", "Typo in keyword (password)", "'my pasword reset link is not wrking'", "Account Access", c13)

def c14():
    o = classified("i was chrged twise for my subscripton and need a refnd")
    return f"{o['suggested_category']} / {o['suggested_priority']}", o["suggested_category"] == "Billing" and o["suggested_priority"] == "High"
check("C14", "Classifier", "Several typos in one message", "'i was chrged twise for my subscripton and need a refnd'",
      "Billing / High", c14, known=True)

def c15():
    o = classified("my acount is lockd and i cannot sing in")
    return f"{o['suggested_category']} / {o['suggested_priority']}", o["suggested_category"] == "Account Access" and o["suggested_priority"] == "High"
check("C15", "Classifier", "Typos in a priority word (locked)", "'my acount is lockd and i cannot sing in'",
      "Account Access / High", c15, known=True)

# ============================================================ C. ACCURACY SETS
def run_set(path, mod=classifier):
    d = pd.read_csv(path); d["clean_message"] = d["message"].apply(clean_text) if "message" in d else d["clean_message"]
    d = mod.classify_dataframe(d)
    return d

def acc(d):
    cat = (d["suggested_category"] == d["expected_category"])
    pri = (d["suggested_priority"] == d["expected_priority"])
    lv = ["Critical", "High", "Medium", "Low"]
    gap = (d["suggested_priority"].map(lv.index) - d["expected_priority"].map(lv.index)).abs()
    return {"n": len(d), "category": round(cat.mean() * 100, 1), "priority": round(pri.mean() * 100, 1),
            "within1": round((gap <= 1).mean() * 100, 1)}, cat, pri

sample = pd.read_csv("data/clean_tickets.csv").merge(pd.read_csv("data/labels.csv"), on="ticket_id")
ACC = {"sample46": acc(classify_dataframe(sample))[0]}
extra = run_set("data/extra_tests.csv"); ACC["extra12"] = acc(extra)[0]
hold = run_set("data/holdout_tests.csv"); ACC["holdout30"], hcat, hpri = acc(hold)

spec = importlib.util.spec_from_file_location("old_rules", "/home/claude/classifier_v1_backup.py")
if os.path.exists("/home/claude/classifier_v1_backup.py"):
    old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
    ACC["extra12_old"] = acc(run_set("data/extra_tests.csv", old))[0]
    ACC["holdout30_old"] = acc(run_set("data/holdout_tests.csv", old))[0]
    ACC["sample46_old"] = acc(old.classify_dataframe(sample))[0]

check("A01", "Accuracy", "46 sample tickets (tuned set)", "labels.csv", "Category and priority at least 90%",
      lambda: (f"category {ACC['sample46']['category']}%, priority {ACC['sample46']['priority']}%",
               ACC["sample46"]["category"] >= 90 and ACC["sample46"]["priority"] >= 90))
check("A02", "Accuracy", "30 fresh tickets (fair test)", "holdout_tests.csv", "Category and priority at least 80%",
      lambda: (f"category {ACC['holdout30']['category']}%, priority {ACC['holdout30']['priority']}%",
               ACC["holdout30"]["category"] >= 80 and ACC["holdout30"]["priority"] >= 80))

# known wrong results (incorrect classifications) -> listed in report
KNOWN = []
for _, r in hold[~((hold.suggested_category == hold.expected_category) & (hold.suggested_priority == hold.expected_priority))].iterrows():
    KNOWN.append({"id": r["ticket_id"], "message": r["message"],
                  "expected": f"{r['expected_category']} / {r['expected_priority']}",
                  "got": f"{r['suggested_category']} / {r['suggested_priority']}",
                  "flagged": bool(r["needs_review"]), "review_type": r["review_type"],
                  "keywords": r["matched_keywords"], "signals": r["priority_signals"]})

# ============================================================ D. DASHBOARD
def errs(at): return [e.value for e in at.exception]
def login(at, u, p):
    at.text_input[0].set_value(u); at.text_input[1].set_value(p); at.button[0].click().run()
def new_app(): return AppTest.from_file(str(PROJ / "app.py"), default_timeout=90).run()

check("U01", "Dashboard", "Page loads", "open app", "No errors, 46 tickets",
      lambda: (f"errors={errs(new_app())}, tickets={dict((m.label, m.value) for m in new_app().metric)['Total tickets']}",
               not errs(new_app())))

def u2():
    at = new_app(); login(at, "support_exec", "wrong")
    return str([e.value for e in at.error]), at.session_state["role"] is None and len(at.error) == 1
check("U02", "Dashboard", "Wrong password", "support_exec / wrong", "Login refused", u2)

def u3():
    at = new_app(); login(at, "viewer", "View@2026")
    boxes = [s.key for s in at.selectbox if s.key and s.key.startswith(("cat_", "pri_", "sta_"))]
    return f"role={at.session_state['role']}, edit boxes={len(boxes)}, add section={len(at.expander)}", at.session_state["role"] == "viewer" and not boxes and not at.expander
check("U03", "Dashboard", "Viewer is read-only", "viewer login", "No edit form, no add section", u3)

def u4():
    at = new_app(); login(at, "support_exec", "Exec@2026")
    sel = [s for s in at.selectbox if s.label == "Choose a ticket"][0]; sel.select(sel.options[0]).run(); tid = sel.value.split()[0]
    before = storage.load_view().set_index("ticket_id").loc[tid]
    [s for s in at.selectbox if s.label == "Priority"][0].select("Low")
    [b for b in at.button if b.label == "Save"][0].click().run()
    after = storage.load_view().set_index("ticket_id").loc[tid]
    ok = after["priority"] == "Low" and after["ai_priority"] == before["ai_priority"] and bool(after["reviewed"])
    return f"{tid}: priority {before['priority']} -> {after['priority']}, AI suggestion kept = {after['ai_priority']}", ok
check("U04", "Dashboard", "Manual correction saved", "editor changes top ticket to Low", "Saved; AI suggestion kept; marked reviewed", u4)

def u5():
    msgs = []
    for args in [("T001", "Nope", "High", "New"), ("T001", "Billing", "Urgent", "New"), ("T001", "Billing", "High", "Done"), ("T999", "Billing", "High", "New")]:
        try: storage.save_correction(*args, user="x"); msgs.append("accepted")
        except ValueError as e: msgs.append(str(e))
    return " | ".join(msgs), all(m != "accepted" for m in msgs)
check("U05", "Dashboard", "Invalid corrections refused", "bad category, priority, status, ticket id", "All 4 refused", u5)

def u6():
    at = new_app(); [m for m in at.multiselect if m.label == "Priority"][0].set_value(["Critical"]).run()
    shown = at.dataframe[0].value["Priority"].unique().tolist()
    return f"priorities shown: {shown}", shown == ["🔴 Critical"]
check("U06", "Dashboard", "Priority filter", "filter = Critical", "Only Critical rows", u6)

def u7():
    at = new_app(); login(at, "support_exec", "Exec@2026")
    ti = {w.label: w for w in at.text_input}
    ti["Customer name"].set_value("Asha Rao"); ti["Customer email"].set_value("asha.rao@example.com")
    [w for w in at.text_area if w.label == "Message"][0].set_value("My website has been down since morning and customers cannot order anything!")
    [b for b in at.button if b.label == "Add ticket"][0].click().run()
    v = storage.load_view(); new = v[v["customer_email"] == "asha.rao@example.com"]
    return (f"added {new['ticket_id'].iloc[0]}: {new['category'].iloc[0]} / {new['priority'].iloc[0]}" if len(new) else "not added"), \
        len(new) == 1 and new["priority"].iloc[0] == "Critical"
check("U07", "Dashboard", "Add a new ticket", "form: website down message", "Added and classified Critical", u7)

def u8():
    ok, text = intake.add_one("Asha Rao", "asha.rao@example.com", "Chat", "My website has been down since morning and customers cannot order anything!")
    return text, (not ok) and "duplicate" in text
check("U08", "Dashboard", "Duplicate new ticket refused", "same email + same message again", "Not added: duplicate", u8)

def u9():
    csv = ('customer_name,customer_email,message,channel\n'
           'Meena K,meena.k@example.com,"I was charged twice for the same order, please refund",Web Form\n'
           'Bad Mail,bad-mail,"Something is broken on my dashboard page today",Chat\n'
           ',no.name@example.com,"missing name here for this ticket",Chat\n'
           'Ravi P,ravi.p@example.com,"",Email\n')
    n, rej = intake.add_from_csv(csv.encode())
    return f"added {n}, rejected {len(rej)}: {rej['reject_reason'].tolist()}", n == 1 and len(rej) == 3
check("U09", "Dashboard", "CSV upload with bad rows", "4 rows: 1 good, 3 bad", "1 added, 3 rejected with reasons", u9)

def u10():
    src = "".join(p.read_text() for p in list(Path("src").glob("*.py")) + [Path("app.py")])
    found = re.findall(r"smtplib|sendmail|send_message|requests\.post|twilio|auto_close|\.reply\(", src)
    return f"forbidden calls found: {found}", not found
check("U10", "Dashboard", "No auto-reply or auto-close code", "scan all source files", "No email/reply/close calls", u10)

def u11():
    os.remove("data/classified_tickets.csv"); at = new_app()
    return f"rebuilt={os.path.exists('data/classified_tickets.csv')}, errors={errs(at)}", os.path.exists("data/classified_tickets.csv") and not errs(at)
check("U11", "Dashboard", "Missing classified file", "delete classified_tickets.csv", "App rebuilds it", u11)

def u12():
    v = storage.load_view().set_index("ticket_id")
    tid = [t for t in v.index if v.loc[t, "needs_review"]][0]
    storage.save_correction(tid, v.loc[tid, "category"], v.loc[tid, "priority"], v.loc[tid, "status"], "support_exec")
    after = storage.load_view().set_index("ticket_id").loc[tid]
    return f"{tid}: needs_review {True} -> {bool(after['needs_review'])}", not after["needs_review"]
check("U12", "Dashboard", "Review flag clears after human check", "save a flagged ticket unchanged", "Flag removed", u12)

# ============================================================ SAVE
df = pd.DataFrame(RESULTS)
out_dir = ROOT / "tests"
df.to_csv(out_dir / "test_results.csv", index=False)
(out_dir / "test_results.json").write_text(json.dumps(
    {"tests": RESULTS, "accuracy": ACC, "known_errors": KNOWN}, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"\n{(df['result'] == 'PASS').sum()} PASS, {(df['result'] == 'KNOWN LIMIT').sum()} KNOWN LIMIT, "
      f"{(df['result'] == 'FAIL').sum()} FAIL (of {len(df)} tests)")
shutil.rmtree(TMP, ignore_errors=True)
