# Demo script (about 5 minutes)

Two modules, in the order the scope of work suggests. All data is fictional.

## Before you start
1. Run `make dev` and open http://localhost:5173.
2. Log in as **Demo administrator**, open **Demo admin**, choose **Reset demo data**, then log out. This restores the
   record numbers and dates used below.
3. Log in as **Exchange operations**. The password is `DEMO_PASSWORD` in `.env`.

Do not show this to the client until their tax reviewer has approved the deadline rules in writing (`blockers.md`).

## 1. Overview (30 seconds)
On the **Dashboard**, point out:
- the "PoC – sample data only" label and the notice at the bottom of every page
- enquiries on the left, exchange cases on the right, most serious first

Say: "Everything here is fictional. The app supports staff. It does not give tax advice, and it cannot send anything."

## 2. A new enquiry (2 minutes)
1. Open **Enquiries**, then **New enquiry**.
2. Paste this text. Replace the date with one about 10 days from today:
   > We have to buy a clinic building in Tampa, FL by January 9 or we lose it. The contract is signed. We still own our
   > old clinic and plan to sell it afterwards. Is there a way to do the exchange in that order?
3. Choose **Save enquiry**, then **Analyse with AI**. It takes about 5 seconds.
4. Point out:
   - **Why this type?** Reverse, with the sentences that support it
   - **Type and facts:** labels show what the AI suggested, and the words it used
   - **Missing information:** the value and the sale status of the old property
   - **Why this priority?** Urgent, because closing is near and facts are missing. Fixed rules decide this, not AI
5. Next to **Estimated value**, choose **Edit**, enter `3200000` and save. The label changes to "Staff confirmed".
6. Show the **Email draft**. Staff edit it and copy it into their own email. There is no send button.
7. Choose **Mark as reviewed**.

## 3. A case with calculated dates (1 minute)
1. Open **Exchange cases**, then **CASE-0015**.
2. Show both deadlines, the calculation basis and the rule version. The completion period is shortened by the tax
   return due date.
3. Go back and open **CASE-0012**, a reverse exchange. It says "Manual review required" and shows no date, because no
   rules are approved for reverse exchanges. Proposed rules exist, but keep them switched off in a client demo.

## 4. A case that needs attention (1 minute)
1. Open **CASE-0004**. The identification deadline is close and its status is unknown.
2. Read **Why flagged?** This comes from the rules.
3. Choose **Explain with AI**. The explanation is labelled as a suggestion.
4. Type a note and choose **Acknowledge**. The history shows who did it and when.
5. Open **Exceptions** for the daily summary, grouped by severity.

## 5. Results and limits (30 seconds)
Show the score table in `eval_report.md`. Say:
- scores come from synthetic data, so they show the approach works, not how accurate it is on real enquiries
- the deadline rules and warning periods still need approval

## If something goes wrong
- **The AI does not answer:** the record is saved and an error with a retry appears. Continue with section 3, which
  works without AI.
- **Numbers do not match this script:** reset the demo data.
