# Demo Script (about 7 minutes)

Practise this twice out loud before the real demo. Keep the app open in one window and the notebook in another.

## Before you start (2 minutes)
- [ ] Terminal in the project folder, run `streamlit run app.py`
- [ ] Browser zoom 80%
- [ ] Delete `data/corrections.csv` and `data/incoming_tickets.csv` if they exist (fresh start)
- [ ] Notebook `day3_classifier.ipynb` open, run all cells once
- [ ] Have the testing report open

## Part 1: The idea (30 seconds)
**Say:** "Support teams get many messages. Urgent ones can get lost. My system reads each ticket, suggests a category and a priority with a reason, and flags the uncertain or urgent ones for a human. It never replies or closes anything by itself."

## Part 2: The data (45 seconds)
**Show:** `data/tickets.csv`.
**Say:** "48 fictional tickets in five categories. I added 6 messy ones on purpose: a duplicate, a blank message, typos, a vague message, a mixed-topic message and a missing date."
**Show:** `rejected_tickets.csv` (2 rows).
**Say:** "The cleaner rejected the blank message and the duplicate and wrote the reason. 46 tickets remain."

## Part 3: The logic (1 minute)
**Show:** `src/classifier.py`, top of the file (the keyword lists).
**Say:** "Each category has keywords. The most points wins. Priority is checked from Critical down: the first matching signal decides. Questions and feedback can never be High. Every result stores the keywords that caused it."

## Part 4: The dashboard (3 minutes)
1. **Dashboard, not logged in.** "Top numbers. Table sorted so Critical tickets come first."
2. **Filter** Priority = Critical. "Four critical tickets: website down, deleted data, fraud, hacked account."
3. **Open T045.** "Message full of typos. The system still found Account Access because it matches close spellings." Point at the reason text.
4. **Open T046** ("Not working. Please help."). "Too vague, so it says Unclear and asks for manual review instead of guessing."
5. **Open T047** (charged twice and cannot log in). "Two topics. Billing wins by the tie-break rule, and it is flagged as mixed."
6. **Log in** as `support_exec`. "Now I can correct tickets."
7. **Correct a ticket:** change a priority, Save. "The original suggestion is kept. The ticket now shows as reviewed and corrected."
8. **Add a new ticket** with the form: "My website has been down since morning and customers cannot order anything." "It is checked, cleaned and classified straight away: Technical Issue, Critical."
9. **Add the same ticket again.** "Rejected as a duplicate."
10. **Log out, log in as `viewer`.** "No edit form and no add section."

## Part 5: Testing (1 minute)
**Show:** the test report, results page and accuracy chart.
**Say:** "42 automatic tests: 40 pass, 2 known limits, 0 failures. On 30 fresh tickets, accuracy went from 60 and 53 percent to 93 and 93. That number is probably too high, because I wrote both the tickets and the rules. The main weakness is typos in priority words."

## Part 6: Close (30 seconds)
"Limits: keyword rules, English only, small data. Next I would collect more labelled tickets and try a small machine-learning model, add real login and a database."

---

# Questions a teacher may ask, with answers

**1. Why keyword rules and not machine learning?**
I only have about 90 tickets. A model needs hundreds. Rules are easy to explain, and every decision has a visible reason, which the assignment asks for.

**2. How is confidence calculated?**
Points of the winning category divided by points of all categories. If Billing has 2 points and Account Access has 2, confidence is 0.5, which is below 0.6, so it is flagged.

**3. Why do Critical and High tickets go to manual review?**
The assignment says a human must review urgent or unclear tickets. A wrong guess on an urgent ticket costs the most.

**4. How does it handle spelling mistakes?**
It compares unknown words with the keyword list using `difflib`. "pasword" matches "password". It only works for category words of 5 or more letters. Priority words like "twice" are not repaired. This is a known limit and test C14 shows it.

**5. Why keep both the original and the clean message?**
The dashboard shows the original so people read the real text. The classifier uses the clean version so matching is reliable.

**6. Why did you not remove stopwords like "not"?**
"not working" and "working" mean opposite things. Removing "not" would break the meaning.

**7. Why is the 100% accuracy on the sample data not trustworthy?**
I tuned the rules while looking at those tickets, like seeing the exam paper first. The fair number comes from the 30 fresh tickets: 93%, and even that is optimistic because I wrote the rules and the tickets.

**8. Why a separate corrections file?**
It keeps the system's original suggestion for audit. It also means re-running the classifier does not erase human corrections.

**9. How does the login work? Is it secure?**
Passwords are stored as salted hashes and compared safely. It is only a demo with two fixed users. A real system needs proper authentication.

**10. How do you make sure it never replies or closes tickets?**
There is no code for that. Test U10 scans the code for email or reply calls. Test C10 checks that classification never changes a status. Only a logged-in human can change a status.

**11. What happens with a message in another language?**
No keyword matches, so the category is Unclear and it goes to manual review. It fails safely.

**12. What does the tie-break rule do?**
When two categories score the same, Billing beats Account Access, which beats Technical Issue, because money problems are the most sensitive. Ties between other categories go to manual review.

**13. What are the biggest limits?**
Keyword rules miss new wording. A mixed-topic ticket gets one category. Test data is small and written by me. The dashboard login is a demo.

**14. What would you do next?**
Collect more real labelled tickets, train a TF-IDF and logistic regression model, compare it with the rules, add real authentication and a database.

**15. Where do new tickets go?**
Into `data/incoming_tickets.csv`. They pass through the same validation, cleaning, duplicate check and classification as the sample data.

**16. What was the hardest problem?**
Priority. First accuracy on fresh tickets was only 53%, because the rules were too narrow. I widened the signal groups and added time-pressure patterns, which raised it to 93%, and I documented the three remaining mistakes.

---

# If something goes wrong in the demo
- **App will not start:** run `pip install -r requirements.txt` again, then `streamlit run app.py`.
- **Page looks stale:** press `R` in the browser, or restart the app.
- **Strange data:** delete `data/corrections.csv` and `data/incoming_tickets.csv`, then restart.
- **Total failure:** show the screenshots and the notebook outputs.
