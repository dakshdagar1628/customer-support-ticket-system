"""Week 5 Day 1 - Make the fictional historical ticket dataset.

Run once from the project root:   python -m src.make_history

It writes:
  data/historical_tickets.csv   156 fictional tickets (Sep - Dec 2026)
  data/history_answer_key.csv   for testing only: which planted issue group
                                each ticket belongs to, and known duplicates

The random seed is fixed, so running it again gives the same file.

Planted scenarios (so we can test if the analytics finds them):
  G1 payment_timeout   payment page times out after release 2.3 (spike in late Nov)
  G2 otp_not_received  login OTP / 2FA SMS not arriving
  G3 android_crash     Android app crashes after app update 5.2 (many reopened)
  G4 invoice_pdf       invoice PDF download fails on Chrome (bug confirmed)
  G5 double_charge     customer charged twice (often after a payment timeout)
  G6 slow_reports      reports module very slow at month end
  G7 reset_email       password reset email not arriving (spam folder)
  plus one-off tickets, 3 duplicate tickets and 6 messy / inconsistent rows.

All names are invented, all emails end in @example.com.
"""
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

SEED = 2026
BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "data" / "historical_tickets.csv"
KEY = BASE / "data" / "history_answer_key.csv"
START = datetime(2026, 9, 1)
AS_OF = datetime(2026, 12, 15, 18, 0)        # same "today" as src/sla.py

FIRST = ["Aarav", "Diya", "Rohan", "Meera", "Karthik", "Ananya", "Vikram", "Sneha", "Arjun",
         "Priya", "Rahul", "Kavya", "Nikhil", "Pooja", "Suresh", "Divya", "Manoj", "Ishita",
         "Varun", "Lakshmi", "Harsha", "Neha", "Sanjay", "Tanvi", "Deepak", "Shreya", "Ajay",
         "Bhavana", "Mohan", "Ritu"]
LAST = ["Sharma", "Menon", "Das", "Jain", "Saxena", "Dutta", "Iyer", "Rao", "Kapoor", "Nair"]

# hours to resolve, normal case (min, max) by priority
RESOLVE_HOURS = {"Critical": (0.5, 3.5), "High": (3, 19), "Medium": (8, 58), "Low": (12, 95)}

# group: (category, subcategory, product, team, priorities, descriptions, resolutions)
GROUPS = {
    "payment_timeout": ("Technical Issue", "Payment failure", "Payments", "Tech Support",
        ["High", "High", "Critical", "Medium"],
        ["Payment page times out after I click Pay.",
         "Getting gateway timeout error 504 at checkout.",
         "Payment keeps processing and then fails with a timeout since the update.",
         "Checkout times out every time, cannot pay for my order.",
         "After the latest update (version 2.3) the payment page shows a timeout error.",
         "Pay button spins for a minute then says request timed out."],
        ["Asked customer to retry; payment went through on second try. Gateway timeout seen in logs.",
         "Engineering confirmed: gateway timeout limit was reduced in release 2.3. Hotfix applied.",
         "Customer retried later and payment worked. Timeout seen in logs.",
         "Workaround: pay with UPI instead of card. Timeout seen in logs."]),
    "otp_not_received": ("Account Access", "OTP / 2FA", "Login/Auth", "L1 Support",
        ["Medium", "High", "Medium"],
        ["OTP SMS is not arriving on my phone, cannot log in.",
         "Two factor code never comes by SMS.",
         "Login OTP comes after 10 minutes, already expired by then.",
         "Not receiving the verification code SMS for login.",
         "OTP not delivered to my registered mobile number."],
        ["Sent OTP by email instead. SMS delivery delay from provider.",
         "Customer logged in with email OTP. SMS delay.",
         "Asked customer to wait and retry; SMS arrived late.",
         "Switched customer to authenticator app."]),
    "android_crash": ("Technical Issue", "App crash", "Mobile App (Android)", "Tech Support",
        ["High", "Medium", "High"],
        ["App crashes on opening after I updated to version 5.2 on Android 14.",
         "Android app closes by itself when I open the orders page.",
         "Since the 5.2 update the app crashes on my Samsung phone (Android 14).",
         "Mobile app crash right after login on Android.",
         "App keeps crashing on Android 14, reinstall did not help."],
        ["Asked customer to clear cache and reinstall.",
         "Asked customer to reinstall the app. Customer says crash came back.",
         "Reinstall worked for now.",
         "Shared older APK as workaround."]),
    "invoice_pdf": ("Technical Issue", "Invoice download", "Billing Portal", "Tech Support",
        ["Medium", "Low", "Medium"],
        ["Invoice PDF download button does nothing in Chrome.",
         "Cannot download invoice PDF, works in Firefox.",
         "Download invoice is not working on Chrome browser.",
         "Clicking download on invoices page does not start any download in Chrome."],
        ["Workaround: use Firefox or Edge. Bug logged BUG-1123: PDF download fails on Chrome.",
         "Sent invoice by email. Known bug BUG-1123 (Chrome).",
         "Customer used Edge, worked. Bug logged BUG-1123: PDF download fails on Chrome."]),
    "double_charge": ("Billing", "Duplicate charge", "Payments", "Billing Team",
        ["High", "High", "Medium"],
        ["I was charged twice for one order.",
         "Money deducted two times, payment page had shown an error first.",
         "Double charge on my card after the payment timed out and I paid again.",
         "Two charges for the same subscription renewal.",
         "Charged twice, please check."],
        ["Refund of duplicate payment raised by billing team.",
         "Duplicate charge confirmed in payment report; refund raised by billing team.",
         "Second payment reversed by billing team."]),
    "slow_reports": ("Technical Issue", "Slow loading", "Reports Module", "Tech Support",
        ["Medium", "Low", "Medium"],
        ["Monthly report takes more than 5 minutes to load.",
         "Reports page very slow today, keeps loading.",
         "Report export is extremely slow at month end.",
         "Sales report does not load, spinner forever."],
        ["Report loaded after peak hours. No fix.",
         "Asked customer to export a smaller date range.",
         "Slow response seen in logs during peak time."]),
    "reset_email": ("Account Access", "Password reset", "Login/Auth", "L1 Support",
        ["Medium", "Low"],
        ["Password reset email never arrives.",
         "Did not get the reset password link.",
         "Forgot password email not coming to my inbox."],
        ["Email was in spam folder. Customer reset password.",
         "Resent reset link; found in spam.",
         "Customer whitelisted our email address, reset worked."]),
}
GROUP_SIZE = {"payment_timeout": 16, "otp_not_received": 12, "android_crash": 10,
              "invoice_pdf": 8, "double_charge": 9, "slow_reports": 7, "reset_email": 6}

# one-off tickets: (category, subcategory, product, team, priority, description, resolution)
ONE_OFF = [
    ("Billing", "GST invoice", "Billing Portal", "Billing Team", "Low",
     "Please send GST invoice for my last payment.", "Shared GST invoice by email."),
    ("Billing", "Change billing date", "Billing Portal", "Billing Team", "Low",
     "How do I change my billing date?", "Explained Billing > Subscription > Change billing date."),
    ("Billing", "Refund status", "Payments", "Billing Team", "Medium",
     "Refund not received yet for cancelled order.", "Shared refund status from billing team."),
    ("Billing", "Invoice details", "Billing Portal", "Billing Team", "Low",
     "Need to update company name on invoice.", "Updated company details for future invoices."),
    ("Billing", "Wrong amount", "Billing Portal", "Billing Team", "Medium",
     "Invoice amount is higher than my plan price.", "Explained extra user charges on invoice."),
    ("Account Access", "Account locked", "Login/Auth", "L1 Support", "High",
     "Account locked after wrong password attempts.", "Unlocked account after verifying owner."),
    ("Account Access", "Change username", "Web Dashboard", "L1 Support", "Low",
     "How to change username on my profile?", "Shared steps for Settings > Profile."),
    ("Account Access", "Add user", "Web Dashboard", "L1 Support", "Low",
     "Please add my colleague as second user.", "Shared invite steps."),
    ("Account Access", "Suspicious login", "Login/Auth", "Security Team", "Critical",
     "Someone logged into my account from another city.", "Security team reset sessions and enabled 2FA."),
    ("Technical Issue", "Notifications", "Mobile App (iOS)", "Tech Support", "Medium",
     "Push notifications not showing on iPhone.", "Asked customer to allow notifications in settings."),
    ("Technical Issue", "Search", "Web Dashboard", "Tech Support", "Medium",
     "Search returns no results for existing items.", "Re-indexed customer data, search works."),
    ("Technical Issue", "File upload", "Web Dashboard", "Tech Support", "Medium",
     "Error 500 when uploading a large file.", "File was over 25 MB limit; asked to compress."),
    ("Technical Issue", "Display issue", "Web Dashboard", "Tech Support", "Low",
     "Font looks blurry on settings page.", "Asked customer to reset browser zoom."),
    ("Product/Service Query", "Plan details", "Web Dashboard", "Product Team", "Low",
     "Does premium plan include phone support?", "Shared premium plan features."),
    ("Product/Service Query", "Export", "Reports Module", "Product Team", "Low",
     "Can I export reports to Excel?", "Shared export steps."),
    ("Product/Service Query", "Mobile availability", "Mobile App (iOS)", "Product Team", "Low",
     "Is the app available on iOS?", "Shared app store link."),
    ("Product/Service Query", "Integration", "Web Dashboard", "Product Team", "Low",
     "Do you support single sign on?", "Explained SSO on enterprise plan."),
    ("General Feedback", "Feature request", "Web Dashboard", "Product Team", "Low",
     "Please add dark mode.", "Feature request logged for product team."),
    ("General Feedback", "Compliment", "Web Dashboard", "L1 Support", "Low",
     "Great support, thank you!", "Thanked customer."),
    ("General Feedback", "Complaint", "Web Dashboard", "L1 Support", "Medium",
     "Wait time on helpline is too long.", "Shared complaint with support lead."),
]

STATUS_OPEN = ["Open", "In Progress", "Pending"]


def _customer(rng, pool):
    return rng.choice(pool)


def _resolve(rng, priority, team, created, slow=False):
    lo, hi = RESOLVE_HOURS[priority]
    hours = rng.uniform(lo, hi)
    if team == "Tech Support":
        hours *= 1.3                      # Tech Support is a bit slower
    if slow:                              # planted delayed resolution
        hours *= rng.uniform(2.5, 4)
    return created + timedelta(hours=hours)


def _date_in(rng, start, end):
    span = (end - start).total_seconds()
    d = start + timedelta(seconds=rng.uniform(0, span))
    return d.replace(minute=rng.choice([0, 10, 20, 30, 40, 50]), second=0, microsecond=0)


def make():
    rng = random.Random(SEED)
    pool = [(f"C{i:03d}", f"{rng.choice(FIRST)} {rng.choice(LAST)}") for i in range(1, 71)]
    rows, key = [], []

    def add(group, cat, sub, prod, team, pri, created, desc, res, open_ticket=False,
            slow=False, reopen=0, cust=None):
        cid, name = cust or _customer(rng, pool)
        if open_ticket:
            status, resolved, res = rng.choice(STATUS_OPEN), None, ""
        else:
            status = rng.choice(["Resolved", "Closed", "Closed"])
            resolved = _resolve(rng, pri, team, created, slow)
            if resolved > AS_OF:          # cannot be resolved in the future
                status, resolved, res = "In Progress", None, ""
        rows.append({
            "ticket_id": "", "customer_id": cid, "customer_name": name,
            "customer_email": name.lower().replace(" ", ".") + "@example.com",
            "channel": rng.choice(["Email", "Chat", "Web Form", "Phone"]),
            "category": cat, "subcategory": sub, "product": prod, "priority": pri,
            "created_at": created.strftime("%Y-%m-%d %H:%M"),
            "resolved_at": resolved.strftime("%Y-%m-%d %H:%M") if resolved else "",
            "status": status, "assigned_team": team, "description": desc,
            "resolution_details": res, "reopen_count": reopen, "sla_status": "",
        })
        key.append({"group": group, "duplicate_of": ""})
        return len(rows) - 1

    # ---- planted groups
    windows = {
        "payment_timeout": [(datetime(2026, 11, 27), datetime(2026, 12, 13, 20))] * 13
                           + [(datetime(2026, 9, 5), datetime(2026, 11, 10))] * 3,
        "double_charge": [(datetime(2026, 11, 28), datetime(2026, 12, 13, 20))] * 6
                         + [(datetime(2026, 9, 10), datetime(2026, 11, 1))] * 3,
        "android_crash": [(datetime(2026, 11, 5), datetime(2026, 12, 15, 12))] * 10,
    }
    for g, size in GROUP_SIZE.items():
        cat, sub, prod, team, pris, descs, ress = GROUPS[g]
        for i in range(size):
            if g in windows:
                created = _date_in(rng, *windows[g][i])
            elif g == "slow_reports":            # month end: 28th - 1st
                month_end = rng.choice([datetime(2026, 9, 29), datetime(2026, 10, 30),
                                        datetime(2026, 11, 29)])
                created = _date_in(rng, month_end, month_end + timedelta(days=2))
            else:
                created = _date_in(rng, START, datetime(2026, 12, 15, 16))
            pri = rng.choice(pris)
            open_t = created > datetime(2026, 12, 8) and rng.random() < 0.7
            reopen = 0
            if g == "android_crash" and rng.random() < 0.6:
                reopen = rng.choice([1, 1, 2])
            elif rng.random() < 0.05:
                reopen = 1
            slow = rng.random() < (0.35 if g in ("payment_timeout", "android_crash") else 0.12)
            res = rng.choice(ress)
            add(g, cat, sub, prod, team, pri, created, rng.choice(descs), res, open_t, slow, reopen)

    # ---- planted open tickets close to their SLA deadline (should be "At Risk")
    near = [("payment_timeout", "High", 19.5, 0), ("android_crash", "High", 20.5, 1),
            ("one_off", "Critical", 3.2, 0), ("otp_not_received", "Medium", 60.0, 0)]
    for g, pri, hours_ago, reopen in near:
        if g == "one_off":
            cat, sub, prod, team, _, desc, res = ONE_OFF[8]     # suspicious login
        else:
            cat, sub, prod, team, _, descs, ress = GROUPS[g]
            desc = descs[0]
        add(g, cat, sub, prod, team, pri, AS_OF - timedelta(hours=hours_ago), desc, "",
            open_ticket=True, reopen=reopen)

    # ---- one-off tickets (fills up to 150 with the duplicates below)
    while len(rows) < 147:
        cat, sub, prod, team, pri, desc, res = rng.choice(ONE_OFF)
        created = _date_in(rng, START, datetime(2026, 12, 15, 16))
        open_t = created > datetime(2026, 12, 6) and rng.random() < 0.6
        add("one_off", cat, sub, prod, team, pri, created, desc, res, open_t,
            slow=rng.random() < 0.08)

    # a few old tickets still open: overdue on purpose
    for i in rng.sample(range(len(rows)), 6):
        r = rows[i]
        if r["status"] in ("Resolved", "Closed") and r["priority"] in ("High", "Medium", "Critical"):
            r["status"], r["resolved_at"], r["resolution_details"] = "Open", "", ""

    # ---- 3 duplicates: same customer, same problem, again within 2 days
    for src_i in [i for i, k in enumerate(key) if k["group"] == "payment_timeout"][:2] + \
                 [i for i, k in enumerate(key) if k["group"] == "otp_not_received"][:1]:
        s = rows[src_i]
        created = datetime.strptime(s["created_at"], "%Y-%m-%d %H:%M") + timedelta(hours=rng.uniform(3, 40))
        created = min(created, AS_OF - timedelta(hours=2)).replace(second=0, microsecond=0)
        new_i = add(key[src_i]["group"], s["category"], s["subcategory"], s["product"], s["assigned_team"],
                    s["priority"], created, s["description"] + " Still not fixed.",
                    s["resolution_details"], cust=(s["customer_id"], s["customer_name"]))
        key[new_i]["duplicate_of"] = src_i

    # ---- sort by date, give ids, write recorded SLA status like a real tool would
    order = sorted(range(len(rows)), key=lambda i: rows[i]["created_at"])
    rows = [rows[i] for i in order]
    key = [key[i] for i in order]
    new_pos = {old: new for new, old in enumerate(order)}
    for n, r in enumerate(rows, start=1):
        r["ticket_id"] = f"H{n:04d}"
    for k in key:
        if k["duplicate_of"] != "":
            k["duplicate_of"] = rows[new_pos[k["duplicate_of"]]]["ticket_id"]

    from src.sla import SLA_HOURS          # same rules as the app
    for r in rows:
        if r["resolved_at"]:
            hours = (datetime.strptime(r["resolved_at"], "%Y-%m-%d %H:%M")
                     - datetime.strptime(r["created_at"], "%Y-%m-%d %H:%M")).total_seconds() / 3600
            r["sla_status"] = "Met" if hours <= SLA_HOURS[r["priority"]] else "Breached"

    # ---- 6 messy rows for data-quality testing
    messy = [
        dict(rows[10], ticket_id="H0151", priority="", description="Payment failed at checkout, timeout error.",
             created_at="2026-12-02 11:00", resolved_at="", status="Open", sla_status=""),
        dict(rows[20], ticket_id="H0152", created_at="2026-11-10 09:00", resolved_at="2026-11-09 17:00",
             status="Resolved", sla_status="Met"),
        dict(rows[30], ticket_id="H0153", resolved_at="", status="Closed", sla_status="Met"),
        dict(rows[40], ticket_id="H0154", category="Shipping", subcategory="Delivery",
             description="Where is my delivery?"),
        dict(rows[50], ticket_id="H0155", description=""),
        dict(rows[60]),                    # repeated ticket_id (copy of an existing row)
    ]
    reason = ["missing priority", "resolved before created", "closed without resolved date",
              "unknown category", "blank description", "repeated ticket_id"]
    for m, why in zip(messy, reason):
        rows.append(m)
        key.append({"group": "messy", "duplicate_of": "", "note": why})

    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    k = pd.DataFrame(key)
    k.insert(0, "ticket_id", df["ticket_id"])
    k["note"] = k.get("note", "").fillna("") if "note" in k else ""
    k.to_csv(KEY, index=False)
    print(f"wrote {len(df)} tickets to {OUT}")


if __name__ == "__main__":
    make()
