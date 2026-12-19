# Week 5 - KPI Definitions, SLA Rules and Assumptions

All numbers on the Management Dashboard follow these definitions.
Data: `data/historical_tickets.csv` (156 fictional tickets, 1 Sep - 15 Dec 2026).

## Dataset columns

| Column | Meaning |
|---|---|
| ticket_id | `H0001` ... must be unique |
| customer_id, customer_name, customer_email | fictional customer (emails end in `@example.com`) |
| channel | Email, Chat, Web Form, Phone |
| category | the 5 Week 3 categories |
| subcategory | more exact problem type, e.g. "Payment failure" |
| product | module the ticket is about, e.g. Payments, Mobile App (Android) |
| priority | Critical, High, Medium, Low |
| created_at, resolved_at | `YYYY-MM-DD HH:MM`, resolved_at empty while open |
| status | Open, In Progress, Pending (waiting on customer), Resolved, Closed |
| assigned_team | L1 Support, Tech Support, Billing Team, Security Team, Product Team |
| description | what the customer wrote |
| resolution_details | what the agent did / found |
| reopen_count | how many times the ticket was reopened |
| sla_status | SLA result written by the old tool (Met / Breached); we re-check it |

The data is made by `python -m src.make_history` (fixed random seed). The scenarios
planted in it are listed at the top of that file. `data/history_answer_key.csv`
says which planted group each ticket belongs to; it is used **only for testing**.

## Sample SLA rules

| Priority | Must be resolved within |
|---|---|
| Critical | 4 hours |
| High | 24 hours |
| Medium | 72 hours (3 days) |
| Low | 120 hours (5 days) |

- Counted in clock hours (24x7) from `created_at`. No business hours or holidays.
- Closed ticket: **Met** if resolved within the limit, else **Breached**.
- Open ticket (Open, In Progress, Pending): **On Track** below 75% of the time,
  **At Risk** from 75%, **Overdue** above 100%.
- **Unknown** when priority is missing or dates are wrong. We do not guess.
- "Today" for open tickets = report date, 15 Dec 2026 18:00 by default
  (can be changed in the dashboard sidebar). Fixed so results can be repeated.
- Pending tickets keep counting time (simple rule; a real SLA would usually pause).

## KPIs

| KPI | Definition |
|---|---|
| Total tickets received | usable tickets in the selection (rejected rows not counted) |
| Open tickets | status Open or In Progress |
| Pending tickets | status Pending |
| Closed tickets | status Resolved or Closed |
| Average resolution time | mean hours from created to resolved, closed tickets with valid dates. Median is shown too because a few slow tickets pull the mean up. |
| SLA compliance % | Met / (Met + Breached) x 100, closed tickets only |
| Reopened ticket % | tickets with reopen_count > 0 / total tickets x 100 |
| Overdue tickets | open tickets past their SLA |
| At-risk tickets | open tickets with 75-100% of SLA time used |
| Top 5 recurring issues | 5 biggest groups of similar tickets (text grouping, 3+ tickets) |
| Category distribution | ticket count per category |

## Pattern rules

| Pattern | Rule |
|---|---|
| Spike (all tickets) | a complete week with at least 1.5x the average of the up to 8 weeks before, and at least 6 more tickets |
| Spike (one subcategory) | a complete week with at least 3 tickets and at least 3x its own average of the weeks before (average at least 0.5) |
| Increasing problem | subcategory with at least 4 tickets in the last 4 complete weeks and at least 1.5x its weekly rate of the 8 weeks before (or none before) |
| Recurring complaint | subcategory reported by 3+ different customers |
| Likely duplicate | same customer, description similarity >= 0.5, within 7 days |
| Recurring issue (text group) | 3+ tickets whose texts are similar (TF-IDF cosine >= 0.30, same category) |

## Confirmed finding vs hypothesis

- **Confirmed** = counted from the data (how many tickets, customers, open, overdue)
  or written by an agent in the resolution notes ("Engineering confirmed ...",
  "Bug logged BUG-1123 ..."). Shown with ✅ and the ticket ids.
- **Hypothesis** = a possible cause the system guesses from a pattern. Shown with 💡,
  the words "not confirmed" and the ticket ids that show the pattern.
  A person must check it before acting.

## Assumptions

- All tickets are fictional. No real customer data.
- One ticket = one problem. A ticket about two problems is counted once.
- `reopen_count` is trusted as written.
- Escalations and actions are recommendations for a team lead; the app never
  changes a ticket.
