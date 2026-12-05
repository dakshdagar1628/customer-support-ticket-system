# Category and Priority Guide

> Generated from `src/classifier.py` by `src/make_guide.py`. Do not edit by hand:
> change the rules in `classifier.py`, then run `python -m src.make_guide`.

Prototype for support-team decision support. All suggestions need human review.
No auto-reply. No auto-close.

## 1. Categories and keywords

Two-word phrases score 2 points, single words 1 point. Category with most points wins.
Simple endings (s, ed, ing) also match. Small typos are matched on words of 5+ letters.

| Category | Meaning | Keywords |
|---|---|---|
| Technical Issue | Product or website not working as it should | `error`, `crash`, `bug`, `slow`, `slowly`, `upload`, `down`, `broken`, `broke`, `freeze`, `frozen`, `blurry`, `button`, `missing`, `deleted`, `glitch`, `outage`, `timeout`, `screen`, `checkout`, `api`, `spelling`, `misspelled`, `tooltip`, `font`, `layout`, `alignment`, `not working`, `not showing`, `not loading`, `keeps loading`, `not responding`, `no results`, `never confirms`, `cannot complete`, `cannot open`, `cant open`, `wont open`, `not opening`, `wont load`, `stopped working`, `stopped returning`, `white screen`, `blank screen` |
| Billing | Money, payment, invoice, refund, subscription charge | `charge`, `charging`, `overcharge`, `refund`, `invoice`, `payment`, `billing`, `bill`, `subscription`, `deducted`, `gst`, `renewal`, `card`, `amount`, `money`, `cancelled`, `cancel`, `fee`, `receipt`, `paid`, `purchase`, `bank` |
| Account Access | Login, password, locked, verification, profile or user change | `login`, `log in`, `logged`, `logged out`, `sign in`, `password`, `reset`, `lock`, `otp`, `2fa`, `authentication`, `two factor`, `verification`, `verify`, `hacked`, `username`, `account`, `profile`, `second user`, `access`, `accessed`, `email address`, `team member`, `workspace`, `logout`, `log out` |
| Product/Service Query | Question about plans, features, availability, sales | `difference`, `available`, `plan`, `license`, `sales`, `pricing`, `discount`, `include`, `hours`, `android`, `ios`, `export`, `excel`, `privacy`, `contract`, `compliance`, `premium`, `integrate`, `integration`, `trial`, `upgrade`, `downgrade`, `student`, `cost`, `evaluating`, `product`, `how much`, `single sign on`, `sso` |
| General Feedback | Praise, complaint about experience, suggestion | `thank`, `great`, `suggestion`, `please add`, `loved`, `love`, `unhappy`, `confusing`, `dark mode`, `design`, `keep it up`, `complaining`, `helpful`, `tutorial`, `wait times`, `nice`, `awesome`, `excellent`, `amazing`, `feedback`, `appreciate`, `disappointing`, `disappointed`, `frustrated`, `would be nice`, `complaint` |
| Unclear (system label) | Too vague to classify | no strong match, or tie between topics |

**Tie-break order:** Billing > Account Access > Technical Issue. Other ties go to Manual Review.

## 2. Priority levels

First level that matches wins: Critical, then High, then Medium, else Low.

| Priority | Meaning | Signals (any one is enough) | Target first response |
|---|---|---|---|
| **Critical** | Service down, data loss, hacking or fraud | `hacked`, `fraud`, `unauthorized`, `unauthorised`, `stolen`, `breach`, `compromised`, `unknown person`, `without my permission`, `without my consent`, `identity theft`, `scam`, `another country`, `deleted`, `data loss`, `website has been down`, `website is down`, `entire website`, `site is down`, `service is down`, `server is down`, `system is down`, `entire system`, `completely down`, `completely broken`, `outage`, `all our users`, `nobody can`, `no one can`, `losing sales` | Within 1 hour |
| **High** | Money problem, blocked user, time pressure | `twice`, `double charge`, `charged again`, `charged but`, `overcharged`, `not received`, `not arrived`, `locked`, `stuck`, `crash`, `cannot proceed`, `cannot complete`, `never confirms`, `deadline`, `urgent`, `urgently`, `asap`, `immediately`, `today`, `tomorrow`, `tonight`, `right now`, `meeting`, `presentation`, `audit`, `\b(in\|within)\s+(\d+\|an?\|one\|two\|three\|a few)\s+(minutes?\|hours?)\b`, `\b(before\|by)\s+(monday\|tuesday\|wednesday\|thursday\|friday\|saturday\|sunday)\b` | Within 4 hours |
| **Medium** | Partial problem or normal request | `cannot`, `cant`, `unable`, `not working`, `not showing`, `not arriving`, `no results`, `error`, `wrong`, `incorrect`, `invalid`, `higher`, `expired`, `forgot`, `reset`, `otp`, `gst`, `renewal`, `cancelled`, `sales`, `license`, `contract`, `compliance`, `freeze`, `frozen`, `blank screen`, `white screen`, `did not get`, `didnt get`, `never received`, `extra fee`, `extra charge`, `money back`, `investigate`, `never signed up`, `delete my account`, `close my account`, `very slow`, `taking too long`, `takes too long`, `unhappy`, `complaining`, `complaint`, `frustrated`, `unacceptable`, `third time`, `fourth`, `\blogg(ed\|ing)\s+(me\s+)?out\b` | Within 1 working day |
| **Low** | Question, feedback, cosmetic issue | none of the above | Within 2 working days |

Extra rules:
- Calm wording (`not urgent`, `no rush`, `not a big deal`) removes the alarm word and caps priority at Medium.
- Product/Service Query and General Feedback are capped at Medium unless a Critical signal appears.

## 3. Manual Review rule

A ticket is flagged when any of these is true:
- message shorter than 6 words
- no keyword matched, or two topics tie (cannot decide)
- confidence below 0.6
- priority is Critical or High (urgent: human must confirm)

The flag clears when a human saves the ticket in the dashboard.

## 4. Known limits
- Keyword rules miss new wording, sarcasm and heavy typos.
- A mixed-topic ticket gets one category only.
- Rules were tuned on the sample tickets, so accuracy there is higher than on new tickets.
- Duplicate check misses reworded copies.

## 5. Data notes
- `data/tickets.csv` = input only. `data/labels.csv` = hand-made answer key, used only for testing.
- `data/extra_tests.csv` (12) and `data/holdout_tests.csv` (30) = extra test tickets with answers.
- All names and emails (`@example.com`) are fictional.
