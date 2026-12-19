# Week 5 - How the Analytics, Root Cause, SLA and Summary Work

Read this with `docs/kpi_definitions.md` (KPIs and SLA rules).
All logic is plain Python + pandas. No external AI service is used.

## 1. Loading and checking the data (`src/analytics.py`)

`load_history()` reads `data/historical_tickets.csv` and checks every row:

| Problem | What the system does |
|---|---|
| repeated ticket_id | keeps the first, rejects the copy |
| created_at missing or wrong format | rejects the row (cannot place it in time) |
| created after the report date | keeps it, SLA = Unknown |
| resolved before created | keeps it, resolution time and SLA = Unknown |
| Resolved/Closed but no resolved date | keeps it, resolution time and SLA = Unknown |
| priority missing or invalid | priority = Unknown, SLA = Unknown |
| category not one of the 5 | category = Unclear |
| blank description | kept in counts, left out of text grouping |
| SLA status written in the file differs from our rule | listed, our rule is used |

Every problem goes into a "data issues" table that the dashboard shows.

## 2. Trends and patterns (`src/analytics.py`)

- `kpis()`: the numbers on top of the dashboard.
- `trend()`: tickets per day / week / month; empty periods are filled with 0 so the chart does not skip them.
- `volume_by()`: counts per category, subcategory, product or team.
- `detect_spikes()`: compares each complete week with the average of up to 8 weeks before it, for all tickets and for each subcategory. The last week is left out because it is not finished.
- `increasing_issues()`: tickets per week in the last 4 complete weeks against the 8 weeks before.
- `recurring_complaints()`: subcategories reported by 3+ different customers.
- `reopened_tickets()`: reopen_count > 0.
- `find_duplicates()`: same customer, description similarity >= 0.5 (TF-IDF cosine), within 7 days.

## 3. Grouping similar tickets (`src/root_cause.py`)

1. Text = description + resolution details (resolution words count half, because agents reuse the same sentences for different problems).
2. Words are cleaned, stopwords removed and stemmed with the Week 4 code (`kb_search.tokenize`), then turned into TF-IDF vectors (`src/text_tools.py`).
3. Tickets are read oldest first. Each ticket joins the group (same category only) whose average vector is most similar, if similarity >= 0.30; otherwise it starts a new group.
4. Merge pass: groups of the same category whose averages are >= 0.30 similar are joined. Without this, one problem could be split depending on the order of tickets.
5. Groups with 3+ tickets are "recurring issues".

Why only inside one category? A refund ticket and a payment-timeout ticket share words like "payment", but they are different problems for different teams.

## 4. Confirmed findings and hypotheses (`src/root_cause.py`)

For each recurring issue:

**✅ Confirmed (facts):**
- how many tickets, customers, first and last date, how many still open
- how many open tickets are past SLA
- a cause written by an agent in the resolution notes, found by the words
  "confirmed", "root cause", "bug logged", "known bug" or a bug id like `BUG-1123`.
  The sentence is quoted as it is.

**💡 Hypotheses (possible causes, not confirmed):**

| Pattern | Rule | What it suggests |
|---|---|---|
| started suddenly | 5+ tickets and 60%+ of the group inside one 3-week window | a change around that date (release, setting, partner) |
| one product | technical issue, 80%+ tickets on one product | the problem is inside that product |
| shared word | 40%+ of descriptions mention a platform / version / channel word (android, chrome, sms, 2.3 ...) | the cause may be linked to that word |
| month end | 60%+ raised on the 28th - 1st | load at month end |
| reopened | 30%+ reopened (at least 2) | the usual fix does not remove the cause |
| two groups together | two groups (5+ tickets, different categories) on the same product, both mostly in the last 4 weeks | the problems may be connected |

Every hypothesis lists the ticket ids that show the pattern. The tests check that
each listed ticket really shows it (for example, that every ticket listed under
"mention 'android'" contains the word).

**🔧 Needs technical investigation** when the issue is technical, has 3+ tickets
and has 2+ open tickets, or 2+ reopened tickets, or started suddenly with 8+ tickets.

## 5. SLA risk and escalation (`src/sla.py`)

- `add_sla_columns()`: target hours, age, hours left and SLA state for each ticket.
- `resolution_stats()`: median and 90th percentile resolution time and breach rate per team and priority.
- `recommend_escalations()` for open tickets:

| Situation | Recommended action |
|---|---|
| Overdue and Critical/High | Escalate to team lead now |
| Overdue and Medium/Low | Raise priority by one level |
| At Risk (75-100% used) | Work on this next |
| On Track, but 40%+ of past similar tickets (same team and priority) missed SLA, and 50%+ time used | Watch: may miss SLA (estimate) |
| Reopened and otherwise low risk | Assign senior agent (reopened) |
| SLA Unknown | Check ticket data |

Risk score = share of SLA time used (+0.25 if reopened), used only for sorting.
These are suggestions. Nothing is changed in the data.

## 6. AI management summary (`src/insights.py`)

The summary is built from the results above, with sentence templates:

1. **What problems are increasing**: from `increasing_issues()` and overall spikes.
2. **What needs immediate attention**: overdue and at-risk tickets (with ids), issues that need investigation.
3. **Possible reasons**: confirmed agent notes, then up to 2 hypotheses per issue, each labelled "HYPOTHESIS (not confirmed)".
4. **Recommended corrective actions**: one rule per finding, for example a sudden start → "ask engineering to review changes made to {product} around {date}", many reopened → "raise a bug for a permanent fix". It also checks the Week 4 knowledge base: if no article fits a top issue, it suggests writing one.

Every summary ends with a note that facts and hypotheses are separated, estimates are
not guaranteed and nothing was changed automatically.

Why no LLM? A language model could write nicer text, but it could also add a cause
that is not in the data. With templates, every sentence can be traced to a number or
a ticket. If an API is added later, the key must be kept in an environment variable,
not in the code, and only the computed numbers (not customer data) should be sent.
