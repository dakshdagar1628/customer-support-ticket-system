"""Day 4 - Streamlit dashboard.   Run:  streamlit run app.py

Shows tickets, filters, detail view with reason, and lets an authorized
user correct category, priority and status.
This app NEVER sends replies and NEVER closes tickets by itself.
"""
import pandas as pd
import streamlit as st

from src import auth, intake, storage

st.set_page_config(page_title="Support Ticket Dashboard", page_icon="🎫", layout="wide")

PRIORITY_ICON = {"Critical": "🔴 Critical", "High": "🟠 High", "Medium": "🟡 Medium", "Low": "🟢 Low"}
PRIORITY_RANK = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}

# ---------------------------------------------------------------- login (sidebar)
st.session_state.setdefault("role", None)
st.session_state.setdefault("user", None)

with st.sidebar:
    st.header("Login")
    if st.session_state["role"]:
        st.success(f"{st.session_state['user']} ({st.session_state['role']})")
        if st.button("Log out"):
            st.session_state["role"] = None
            st.session_state["user"] = None
            st.rerun()
    else:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Log in"):
                role = auth.authenticate(username, password)
                if role:
                    st.session_state["role"], st.session_state["user"] = role, username.strip()
                    st.rerun()
                else:
                    st.error("Wrong username or password.")
        st.caption("Not logged in = read only.")

# ---------------------------------------------------------------- load data
try:
    tickets = storage.load_view()
except Exception as exc:  # show a clear message instead of a crash
    st.error(f"Could not load ticket data: {exc}")
    st.stop()

st.title("🎫 Customer Support Ticket Dashboard")
st.caption("Suggestions only. A human must review urgent or unclear tickets. "
           "This tool never sends replies or closes tickets by itself.")

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))
if "import_rejected" in st.session_state:
    st.warning("These rows were NOT added:")
    st.dataframe(st.session_state.pop("import_rejected"), hide_index=True)

# ---------------------------------------------------------------- add new tickets (editor only)
if st.session_state["role"] == "editor":
    with st.expander("➕ Add new tickets"):
        st.caption("Use only fictional or authorized customer data. "
                   "New tickets get checked, cleaned and classified like the sample data.")
        tab_one, tab_csv = st.tabs(["Single ticket", "Upload CSV"])
        with tab_one:
            with st.form("add_form", clear_on_submit=True):
                new_name = st.text_input("Customer name")
                new_email = st.text_input("Customer email")
                new_channel = st.selectbox("Channel", intake.CHANNELS)
                new_message = st.text_area("Message", max_chars=intake.MAX_MESSAGE_LEN)
                if st.form_submit_button("Add ticket"):
                    ok, text = intake.add_one(new_name, new_email, new_channel, new_message)
                    if ok:
                        st.session_state["flash"] = text
                        st.rerun()
                    else:
                        st.error(text)
        with tab_csv:
            st.caption("Required columns: customer_name, customer_email, message. "
                       "Optional: channel, received_date.")
            upload = st.file_uploader("CSV file", type="csv")
            if upload is not None and st.button("Import file"):
                try:
                    added, rejected = intake.add_from_csv(upload.getvalue())
                    st.session_state["flash"] = f"Imported {added} ticket(s), {len(rejected)} rejected."
                    if len(rejected):
                        st.session_state["import_rejected"] = rejected
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

# ---------------------------------------------------------------- summary numbers
open_mask = tickets["status"] != "Resolved"
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total tickets", len(tickets))
c2.metric("Critical (open)", int(((tickets["priority"] == "Critical") & open_mask).sum()))
c3.metric("Needs manual review", int(tickets["needs_review"].sum()))
c4.metric("Resolved", int((~open_mask).sum()))

# ---------------------------------------------------------------- filters (sidebar)
with st.sidebar:
    st.header("Filters")
    f_cat = st.multiselect("Category", storage.CATEGORIES, default=storage.CATEGORIES)
    f_pri = st.multiselect("Priority", storage.PRIORITIES, default=storage.PRIORITIES)
    f_sta = st.multiselect("Status", storage.STATUSES, default=storage.STATUSES)
    only_review = st.checkbox("Only tickets needing manual review")
    search = st.text_input("Search in message")

view = tickets[tickets["category"].isin(f_cat)
               & tickets["priority"].isin(f_pri)
               & tickets["status"].isin(f_sta)]
if only_review:
    view = view[view["needs_review"]]
if search.strip():
    view = view[view["message"].str.contains(search.strip(), case=False, regex=False)]

# what to handle first: open tickets, most urgent first, oldest first
view = view.assign(_resolved=(view["status"] == "Resolved"),
                   _rank=view["priority"].map(PRIORITY_RANK))
view = view.sort_values(["_resolved", "_rank", "received_date"]).drop(columns=["_resolved", "_rank"])

# ---------------------------------------------------------------- ticket list
st.subheader(f"Tickets ({len(view)})")
st.caption("Sorted: open tickets first, most urgent first, oldest first.")

if view.empty:
    st.info("No tickets match these filters.")
    st.stop()

table = pd.DataFrame({
    "Ticket": view["ticket_id"],
    "Received": view["received_date"],
    "Category": view["category"],
    "Priority": view["priority"].map(PRIORITY_ICON),
    "Status": view["status"],
    "Review": view.apply(lambda r: f"⚠ {r['review_type']}" if r["needs_review"] else "", axis=1),
    "Edited": view["is_corrected"].map({True: "✎ corrected", False: ""}),
    "Message": view["message"].str.slice(0, 70),
})
st.dataframe(table, hide_index=True)
st.download_button("Download this list (CSV)", table.to_csv(index=False), "tickets_view.csv", "text/csv")

# ---------------------------------------------------------------- detail view
st.divider()
st.subheader("Ticket detail")

ids = view["ticket_id"].tolist()
chosen = st.selectbox("Choose a ticket", ids,
                      format_func=lambda i: f"{i}  |  {view.loc[view['ticket_id'] == i, 'priority'].iloc[0]}  |  "
                                            f"{view.loc[view['ticket_id'] == i, 'message'].iloc[0][:60]}")
t = view[view["ticket_id"] == chosen].iloc[0]

left, right = st.columns([3, 2])
with left:
    st.markdown(f"**{t['ticket_id']}** · received {t['received_date']} · via {t['channel']}")
    st.markdown(f"**Customer:** {t['customer_name']}")
    st.info(t["message"])
    st.markdown("**Why the system suggested this**")
    st.write(t["reason"])
    if t["review_reasons"]:
        st.warning(f"Manual review reason: {t['review_reasons']}")
    if t["reviewed"]:
        st.success(f"Reviewed by {t['edited_by']}")

with right:
    st.markdown("**System suggestion**")
    st.write(f"Category: {t['ai_category']}")
    st.write(f"Priority: {t['ai_priority']}  ·  Confidence: {t['confidence']}")
    st.markdown("**Current values**")
    st.write(f"Category: {t['category']}")
    st.write(f"Priority: {t['priority']}")
    st.write(f"Status: {t['status']}")

# ---------------------------------------------------------------- manual correction
st.subheader("Manual correction")
if st.session_state["role"] != "editor":
    st.info("Log in as an authorized support executive (sidebar) to correct this ticket.")
else:
    with st.form("edit_form"):
        new_cat = st.selectbox("Category", storage.CATEGORIES,
                               index=storage.CATEGORIES.index(t["category"]), key=f"cat_{chosen}")
        new_pri = st.selectbox("Priority", storage.PRIORITIES,
                               index=storage.PRIORITIES.index(t["priority"]), key=f"pri_{chosen}")
        new_sta = st.selectbox("Status", storage.STATUSES,
                               index=storage.STATUSES.index(t["status"]), key=f"sta_{chosen}")
        st.caption("Saving also marks the ticket as reviewed by you.")
        if st.form_submit_button("Save"):
            try:
                storage.save_correction(chosen, new_cat, new_pri, new_sta, st.session_state["user"])
                st.session_state["flash"] = f"Saved {chosen}."
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
