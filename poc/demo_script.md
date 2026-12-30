# Demo script (about 10 minutes)

What to click and what to say. Short of time? Do sections 2, 3 and 5. All data is fictional.

Do not show this to the client until their tax reviewer has approved the deadline rules in writing (`blockers.md`).

## Before you start
1. Open the app: http://172.105.58.194:8002/ on the server, or run `make dev` and open http://localhost:5173.
2. Log in as **Demo administrator**, open **Demo admin**, choose **Reset demo data**, then log out. This restores the
   record numbers and dates used below.
3. Log in as **Exchange operations**.

## 1. What we built (1 minute)
Say:
> "In a 1031 exchange, someone sells an investment property, buys another, and can delay the tax if they meet strict
> dates. Staff have two problems: sorting new enquiries quickly, and never missing a deadline. This app helps with both.
>
> The AI reads and writes text. Fixed rules calculate dates and priorities. People make the decisions."

On the **Dashboard**, point out:
- the "PoC – sample data only" label
- enquiries on the left, exchange cases on the right, most serious first

## 2. A new enquiry (3 minutes)
1. Open **Enquiries**, then **New enquiry**. The grey examples show what goes in each field.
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

Say: "The AI did the reading and the first draft. A person checked it."

## 3. A case with calculated dates (1 minute)
1. Open **Exchange cases**, then **CASE-0015**.
2. Show both deadlines, the calculation basis and the rule version. The completion period is shortened by the tax
   return due date.
3. Go back and open **CASE-0012**, a reverse exchange. It says "Manual review required" and shows no date, because no
   rules are approved for reverse exchanges. Proposed rules exist, but keep them switched off in a client demo.

Say: "No AI is used for these dates. When the app is not sure, it says so instead of guessing."

## 4. A case that needs attention (1 minute)
1. Open **CASE-0004**. The identification deadline is close and its status is unknown.
2. Read **Why flagged?** This comes from the rules.
3. Choose **Explain with AI**. The explanation is labelled as a suggestion.
4. Type a note and choose **Acknowledge**. The history shows who did it and when.
5. Open **Exceptions** for the daily summary, grouped by severity.

## 5. How the AI is used (2 minutes)
The app uses an OpenAI model in two places only, and only when someone clicks a button.

| Button | What the AI gets | What it gives back |
|---|---|---|
| **Analyse with AI** | The enquiry text, the known facts and the contact's role | Type, facts, contradictions, next steps, email draft |
| **Explain with AI** | The case facts, notes and the flags already raised | A plain explanation and a next step for each flag |

Walk through one enquiry:
1. **Send:** the app sends the text with written instructions, such as "use only what the enquiry says". The name,
   email and phone fields are not sent. If someone types a name inside the message, that is sent.
2. **Answer in a fixed form:** the AI must fill in set fields, so the app never has to guess what it meant.
3. **Check:** code checks that the facts and quotes appear in the enquiry. It turns the wording into dates and
   amounts, and rejects known promises such as "tax free".
4. **Decide:** fixed rules set the priority. Unclear enquiries go to a person.
5. **Confirm:** staff confirm or correct every value, and the app records who did it.

| Done by AI | Done by fixed rules | Done by staff |
|---|---|---|
| Read messages | Calculate deadlines | Confirm facts |
| Suggest the type and facts | Set the priority | Approve and send emails |
| Draft emails and explanations | Raise flags | Resolve flags |

Say: "We did not train a model. We use an existing one, give it clear instructions and check its answers."

## 6. Results and limits (1 minute)
SYNTHETIC scores, from 36 made-up enquiries and 46 made-up cases kept apart from the tuning data:

| Check | Result |
|---|---|
| Enquiry type, clear enquiries | 100% (29 of 29) |
| Unclear enquiries sent to a person | 100% (7 of 7) |
| Deadline dates | 100% (35 of 35) |
| Flags match the written rules | 100% (46 of 46) |
| Weakest fact, the transaction stage | 91% to 94%; our target was 95% |
| Facts the enquiry did not support | 1 or 2 per run; our target was 0 |

Say:
- "These are made-up examples. They show the approach works, not how accurate it is on real enquiries."
- "The AI still makes small mistakes. That is why staff review everything."
- "The deadline rules and warning periods still need approval."

## Questions you may get
- **Can the AI get a deadline wrong?** It never calculates one. A person can still enter a wrong date, so the app also
  checks for dates that do not agree.
- **What if the AI is down?** The enquiry is saved and can be analysed later. Deadlines and flags work without AI.
- **What if a message tries to trick the AI?** The enquiry is treated as information, never as instructions. None of
  the 3 planted attempts in the test changed the result, but that is a small test.
- **Is our data used for training?** We have not used any client data. The app asks OpenAI not to store the answers.
  The provider's data terms must be approved before real data is used.
- **Can it send emails or connect to our systems?** Not in this PoC.
- **Is it ready for real clients?** No. It first needs approved rules, HTTPS, proper accounts and a security review.

## If something goes wrong
- **The AI does not answer:** the record is saved and an error with a retry appears. Continue with section 3, which
  works without AI.
- **Numbers do not match this script:** reset the demo data.
