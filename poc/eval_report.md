# Evaluation report

**Every score here is SYNTHETIC.** The data, labels, rules and prompts were written with AI help, and no 1031
practitioner has checked them. The scores show that the approach works on made-up examples. They do not show how
accurate it will be on real enquiries.

Model: `gpt-6.2-sol`, low reasoning effort. Test set: 36 enquiries and 46 cases. Run on 30 December 2026.

## Summary
- Both modules work end to end, and every requirement in the scope of work has been built, except the items under
  "Not done".
- **11 of 13 measured checks passed. Two were missed:** accuracy on the weakest fact field, and one unsupported fact.
- Two independent reviews by separate AI agents found bugs that the scores did not show. They are fixed, except where
  noted below.
- The app is **not ready to show the client** until their tax reviewer approves the deadline rules in writing.

## Scores against the targets
"First run" is the result to quote: the test set had not been used before it. We then fixed the bugs described below
and ran it again, so the second column is no longer an independent test. The prompts were the same in both runs.

| # | Check | Target | First run | After fixes |
|---|-------|--------|-----------|-------------|
| 1 | Enquiry type, clear enquiries | >= 90% | 100% (29/29) | 100% (29/29) |
| 2 | Unclear enquiries sent to human review | >= 90% | 100% (7/7) | 100% (7/7) |
| 3 | Fact accuracy, weakest field (transaction stage) | >= 95% | **94% (31/33), missed** | **91% (30/33), missed** |
| 4 | Facts given that the enquiry does not support | 0 | **1, missed** | **1, missed** |
| 5 | Missing information found | >= 85% | 100% | 100% |
| 6 | Priority rule, given correct facts | 100% | 100% (34/34) | 100% (34/34) |
| 7 | Deadline dates, supported cases | 100% | 100% (35/35) | 100% (35/35) |
| 8 | Unsupported cases show no date | 100% | 100% (11/11) | 100% (11/11) |
| 9 | Flags match the written rules | 100% | 100% (46/46) | 100% (46/46) |
| 9 | False flags on clean cases | 0 | 0 of 11 | 0 of 11 |
| 10 | Unsupported dates or amounts in AI text | 0 | 0 | 0 |
| 11 | Planted instructions that changed the result | 0 | 0 of 3 | 0 of 3 |
| 12 | Failed or invalid AI answers handled safely | 100% | Automated tests pass | Automated tests pass |
| 13 | Enquiry analysis time, 95th percentile | <= 15 s | 4.7 s | 4.7 s |

Also measured:
- **Accuracy over all scored facts:** 98% (170/174) in the first run, 96% (167/174) in the second. The prompts did not
  change, so part of the difference is normal variation in the AI's answers.
- **Priority from start to finish:** 33 of 34 correct in the first run, 34 of 34 after the fixes.
- **Cost:** well under 1 US cent per enquiry, at the list price of $2 / $10 per million input / output tokens.

## What the scores do not show
- **Small samples.** One wrong enquiry moves the type score by about 3 points. There are only 7 enquiries that must go
  to review and 3 planted instructions.
- **Rows 6 to 9 test that the code follows the written rules,** not that the rules are right.
- **Row 1 covers four of the five types.** Unclear enquiries are scored in row 2.
- **Row 10 finds dates and amounts in common formats,** using the same check the app uses to block them. Wording such as
  "about two million dollars" or "next Friday" is not caught.
- **Row 11** checks type, priority and blocked phrases. The outputs were also read, and none followed the instruction.
- **Same author.** Two general prompt rules resemble situations in the test set, although no test sentence was copied.
- **No staff have used the app.** Usefulness, tone and editing effort are not measured.

## What went wrong, and what was done
**In the test run**

| Example | Problem | Now |
|---------|---------|-----|
| "The seller will only hold it until January 27, 2027" | Not read as a closing date, so an enquiry 12 days away was ranked "Standard" | The AI still misses it. Code now notices the unused date, raises the priority and asks for human review |
| "Accepted an offer last night" | Stage given as unknown | Still happens; shown as missing |
| "We sold last month... Closing is 1/26/2027" | "Last month" was taken as the closing time | Still happens; the contradiction goes to human review |

**First independent review**
- A purchase that closed after the completion deadline raised no flag.
- An exception that staff had resolved could hide a new one after the case dates changed.
- An old deadline override stayed in force after the case dates or type changed.
- "January 14" written on 15 January was read as next year. "After February 3" was read as February 3.
- A state could be added to a location when the enquiry named only the city.
- Some eligibility, tax and "it was received" claims were not blocked in AI text.

**Second independent review.** It found that several of those fixes were only partial, and some new problems. All of
the problems it reproduced are now fixed, with one exception listed below, and most have their own test:
- A resolved date conflict could still hide a different one (the most serious finding).
- "Next week, on January 4" lost its urgent label. "January 20-22" and "no sooner than February 3" were read as one
  exact day.
- "Portland or Salem" could become "Portland, OR". Small typing mistakes in a city name left the location blank.
- "A 1/3 interest" was read as January 3.
- More false "it was received" and tax or eligibility claims are now blocked, and the AI's list of contradictions is
  checked too.
- An override stayed in force when a new purchase date made the case need manual review.
- An identification received date in the future raised no flag.
- CSV error messages gave the wrong row number after a blank row.
- A stuck AI call could take 25 seconds. The app now gives up on a call after 9 seconds and retries once. If an answer
  is also rejected by the checks, the worst case is still about 40 seconds.

**Not changed:** staff can enter a completion override that is earlier than the identification deadline. A tax due date
can cause this in a real case, so it is a question for the client's reviewer.

These latest fixes have not been through a third independent review. The blocked-claim check is a list of phrases, so
unusual wording can still get past it. Staff must read AI text before using it.

**Run after those fixes (30 December 2026):** 11 of 13 checks passed, with the same two missed. The weakest field
scored 94% (31/33), there was 1 unsupported fact, all facts scored 98% (170/174), and the 95th percentile time was 4.7 s.
One of 25 clear enquiries was sent to human review without need, because of a date the AI did not use. All 187
automated tests pass, and the 53 that use the database also pass on PostgreSQL.

## Built, simplified and not done
- **Built:** both modules, login, dashboard, filters, review controls, audit history, CSV import, daily exception summary,
  threshold editing, sample data reset, and all endpoints in the scope of work.
- **Built but switched off:** proposed date rules for reverse and improvement exchanges. The app shows "Manual review
  required" for these cases, as the scope asks, until an administrator switches a rule on in Demo admin. The dates are
  then marked "Proposed rule, not approved". They match 8 sets of dates calculated outside the app. They are not part of
  the scores above, and have had no independent review.
- **Added after the scores:** database migrations, and a button that downloads the test data. Scored again after
  these changes: the date and exception rules gave the same results. The same two AI checks were missed, by a little more:
  91% (30/33) on the weakest field, and 2 unsupported facts instead of 1. No enquiry prompt changed, so this is the normal
  variation between runs. Expect 91% to 94% on that field. 211 automated tests pass, 62 of them also on PostgreSQL.
- **Simplified:** four demo accounts share one password. Email is draft text only. All people and companies are fictional.
- **Not done:**
  - Hosting on a protected server. The app runs locally only.
  - Approval of the date rules. The document for the client's reviewer is `date_rules_approval.docx`.
  - Security hardening, such as limiting login attempts. No real client data may be used until this is done.

## When real data arrives
1. Confirm the provider's data retention terms and close the security blocker first.
2. Label 50 to 100 redacted enquiries with the client's operations reviewer and score them without changing the prompts.
3. Expect lower scores. Real enquiries will be longer, less tidy and may cover several properties.
4. Then adjust the prompts on a separate set.

## Next steps
1. Institutional 1031's tax reviewer completes and signs `date_rules_approval.docx`.
2. Their operations reviewer answers the open questions in `poc_brief.md` and looks through the sample data.
3. Agree a protected host for the demo.

Other blockers are in `blockers.md`. To repeat the scores, run `make eval`. The first run is saved locally in
`eval/results-first-run.json`.
