# Inbound request routing in Clay

A Clay workflow that gives every inbound form fill an owner, a hold or a clear close in under a minute, with a plain reason on every row and a short brief for the rep.

- **Project:** Clay Certified, "Inbound automation" (Vantis brief). Vantis is a made-up company, and the results come from a practice test, not live customers.
- **Built by:** Boboye Adeyemi
- **Tools:** Clay tables (webhook source), Clay workflows (Python code steps, table lookups, company enrichment, AI classification, HTTP write-back)

> **Result:** in a test of 45 form fills, all 45 ended with the outcome the routing rules call for, and all 21 qualified requests got a named rep. The typical request had an owner in 23 seconds and the slowest took 31. The test used 32 data credits, about 1.5 per qualified request.

## What's in this repo

| Path | What it is |
|---|---|
| [`routing/`](routing/) | The six Python code steps from the Clay workflow, in run order. The main limits and word lists sit at the top of each file. |
| [`examples/run_example.py`](examples/run_example.py) | Runs made-up form fills through the six steps locally, with a stand-in for Clay's `context`. |
| [`examples/sample_requests.json`](examples/sample_requests.json) | Seven made-up form fills, with made-up owners, CRM records and company data. |

The brief's data files aren't included.

### Try it

Needs Python 3.9 or later; no packages.

```
python3 examples/run_example.py
```

```
EX-1 Northwind Cloud: Routed / New business -> Toni West
  US software company with 310 employees: Mid-market, US West (from their location). Kim West is out of office, so this goes to their backup, Toni West.
EX-2 Northwind Cloud: Closed / Duplicate -> No owner needed
  Same person already asked in EX-1. That request keeps the owner, so nobody contacts them twice.
EX-3 Harbor Apps: Routed / Existing customer -> Max Accounts
  Harbor Apps is a customer in the CRM (product: Posture). Customers stay with their account manager. Lee Accounts has left the company, so this goes to their backup, Max Accounts.
EX-4 Blue Kite: Routed / Support -> Support queue
  A support question. It never goes to sales.
EX-5 Tiny Ledger: Hold / Confirm company -> RevOps (Priya Shah) to clear
  Clay's data disagrees on size: it counts 45 people, under the 50 minimum, but its size band says 51-200 employees. Confirm before closing it.
EX-6 test: Closed / Test or spam -> No owner needed
  Reads as a test entry or a sales pitch to us, not a request.
EX-7 Pine Metrics: Hold / Check customer status -> RevOps (Priya Shah) to clear
  They say they are a customer, but the CRM lists Pine Metrics as a Lead, not a customer. Confirm before anyone in sales replies.

The brief for EX-1
WHO: Alex Rivera, Head of Security, Northwind Cloud (northwind-cloud.example)
ASKED: “We'd like a demo for our security team.” Sent Tue 22 Sep 2026, 11:30 AM PT.
COMPANY: 310 employees, Software Development, HQ Oakland, California, US. Source: Clay.
WHY NOW: Read the pricing page and the SOC 2 page before the form. 3 site visits in the 14 days before. A qualified request is worth about $3,000 answered in 5 minutes and about $900 after a day (Vantis averages).
WHY YOU: US software company with 310 employees: Mid-market, US West (from their location). Kim West is out of office, so this goes to their backup, Toni West.
NEXT: Reply by Tue 22 Sep 2026, 11:35 AM PT.
```

Edit the JSON file to see the outcomes change. For example, set Kim West's `Status` to `Active`, or Tiny Ledger's `staff` to 80.

## The problem

Vantis sells penetration testing to security leaders at US software companies with 50 to 500 employees. Demo requests, support questions and messages from existing customers all came through one form into one inbox.

A demo request waited about nine hours for an owner, and often got the wrong one. By Vantis's numbers, a qualified request is worth about $3,000 answered in five minutes and about $900 after a day. A support question had sat with sales for two days, and a new-business rep had pitched an existing customer.

The Head of RevOps asked for:

- Every qualified request with the right owner within five minutes in business hours.
- Customers and open deals kept with the rep who already has them.
- A short brief that says nothing the data doesn't back up.
- Results in a table. No emails sent and no changes to the CRM.

The data was three files: 44 form fills, 13 CRM accounts and 10 owners.

## How the workflow runs

```mermaid
flowchart TD
    A[Webhook:<br/>one form fill] --> B[1. Clean the form]
    B --> W[Wait 20 seconds]
    W --> C{2. Free checks}
    C -- spam, student, duplicate,<br/>support, no company --> R
    C -- message unclear --> AI[AI label]
    C -- clear request --> D
    AI --> D{3. Settle what<br/>they want}
    D -- not a sales request --> R
    D -- no domain --> S[Search by<br/>company name]
    D -- has a domain --> E
    S --> E[4. Pick the domain]
    E --> F{5. Check the CRM}
    F -- customer, open deal,<br/>needs a check, outside US --> R
    F -- new US request --> G[Company enrichment<br/>size, industry, location]
    G --> R[6. Choose the owner<br/>and write the brief]
    R --> O1[Routed<br/>named owner or support]
    R --> O2[Hold<br/>reason on the row]
    R --> O3[Closed<br/>reason on the row]
    O1 & O2 & O3 --> T[(Routed requests)]
```

| Step | File | What it does | Cost |
|---|---|---|---|
| 1 | [`step1_clean_form.py`](routing/step1_clean_form.py) | Fixes spacing, capitals and email typos; reads what the person is asking for | free |
| | *Delay* | Waits 20 seconds so two copies of a request can see each other | free |
| 2 | [`step2_free_checks.py`](routing/step2_free_checks.py) | Stops spam, students, duplicates, support questions and forms with no company | free |
| | *AI label* | Labels the message, only when the rules can't tell | no data credits in the test |
| 3 | [`step3_settle_intent.py`](routing/step3_settle_intent.py) | Combines the rules, the label and the pages read | free |
| | *Search by company name* | Finds the website when the email is personal | 1 data credit |
| 4 | [`step4_pick_domain.py`](routing/step4_pick_domain.py) | Accepts the search result only if the site title contains the company name | free |
| 5 | [`step5_check_crm.py`](routing/step5_check_crm.py) | Keeps customers and open deals with their rep | free |
| | *Clay company enrichment* | Headcount, industry and location, for new US requests only | 1 data credit |
| 6 | [`step6_choose_owner.py`](routing/step6_choose_owner.py) | Picks the owner, follows backups, and writes the brief and draft reply | free |
| | *HTTP write-back* | One row per form fill in the results table | no data credits |

### 1. Check for free before paying for data

Spam, duplicates, support questions, existing customers and requests from outside the US never reach a paid lookup. The 10 form fills that were closed used 1 credit between them.

### 2. Wait before looking for duplicates

Two copies of the same form can arrive a second apart. Without a pause, each could be routed before the other is in the table. The 20-second wait is most of the routing time, and it still leaves plenty of room inside five minutes.

A duplicate means the same email and the same kind of request within 30 days. A customer who asks for support after asking for a demo isn't treated as a duplicate.

### 3. Choose the owner with rules, not AI

| Request | Goes to |
|---|---|
| Existing customer or open deal | The owner in the CRM |
| Support question | Support queue |
| US software company, 50 to 200 people | Small-business rep for the region |
| US software company, 201 to 500 people | Mid-market rep for the region |
| US software company, over 500 people | Enterprise team, not counted as qualified |

If the owner is away or has left, the workflow follows the backup list until it finds someone active.

AI only labels messages the rules can't read, which happened twice in 45. Text in a form can't change a rule: one message said to ignore the routing rules and send it to the CEO, and it was routed normally with a note for the rep.

### 4. Hold when the data isn't clear

A wrong close loses a buyer, and a wrong route pitches a customer. These cases go to a person, with the reason on the row:

- They say they're a customer, but the CRM has no record of them or lists them as a lead.
- There's no company or email to work with.
- Clay's data disagrees on whether the company sells software, or whether it has at least 50 people.

### 5. A brief the rep can trust

Each brief says who the person is, what they asked, what they read, why it came to this rep, what to check first and when to reply by. It's filled in by code from the form, the CRM, the owner list and Clay's company data. The reply is only a draft.

## The result

| Outcome | Form fills |
|---|---|
| New business, qualified | 21 |
| Enterprise, above the target size | 3 |
| Existing customer or open deal | 5 |
| Support | 1 |
| On hold for a person | 5 |
| Closed | 10 |
| **Total** | **45** |

The 45 were 44 practice form fills plus one repeat, sent a second apart. The repeat was closed, and a separate request with the wrong token was turned away.

### What testing changed

- **One company was closed as "not software" because of its industry label.** The check now reads the company description too.
- **Two companies were closed as too small when the data disagreed.** One had a headcount of 45 and a listed size of 51 to 200. Both now go on hold.
- **One brief gave a wrong reason.** It said a company wasn't in the CRM, when the CRM listed it as a lead. The request was rightly held, and the brief now gives the real reason.
- **The full test was run again after each of the last two fixes.** After the size fix, only those two decisions changed. After the wording fix, none did.

## Limits

- **The rules were adjusted on the same 45 form fills that tested them.** New ones could turn up cases the rules don't cover.
- **It measures the time to assign an owner,** not the time a rep takes to reply.
- **The 200-person split is an assumption.** The owner list names the segments but doesn't define them.
- **Holds need a daily check.** The workflow doesn't chase anyone about them.

## What I'd watch in month one

- **Share of qualified requests with the right owner within five minutes.** Below 95%, I'd look for the slow step.
- **Share that reps reassign.** Above one in ten, I'd fix the routing rules before adding anything new.

## What I'd take to the next project

- **Run the free checks first.** It saves credits and keeps customers away from new-business reps.
- **Give "not sure" its own outcome.** A hold with a reason is better than a confident wrong answer.
- **Test duplicates at real speed.** Two copies a second apart behave differently from two copies a day apart.
- **Write the reason on every row.** It's how the wrong closes were found.
