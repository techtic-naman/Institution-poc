"""Score the pipeline against ground truth. `make eval` uses the held-out data/test.

While tuning, use only the dev data: backend/.venv/bin/python eval/run_eval.py --split dev
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "eval"), str(ROOT / "backend")]

from metrics import percentile, precision_recall_f1  # noqa: E402

from app import explain, llm, triage  # noqa: E402
from app.config import settings  # noqa: E402
from app.deadlines import CaseFacts, calculate  # noqa: E402
from app.exception_rules import evaluate  # noqa: E402
from app.rules_config import business_date, default_thresholds, prompt  # noqa: E402
from app.text_facts import unsupported  # noqa: E402

SCORED_FACTS = [*triage.CORE_FACTS, "closing_timing_text"]
WORKERS = 10
T = default_thresholds()


def load(split: str, name: str) -> list[dict]:
    path = ROOT / "data" / split / f"{name}.json"
    if not path.exists():
        raise SystemExit(f"{path} not found. Run `make data` first.")
    return json.loads(path.read_text())


def blank(value) -> bool:
    return value in (None, "", "unknown")


def same(field: str, got, want) -> bool:
    if blank(got) or blank(want):
        return blank(got) and blank(want)
    if field == "closing_timing_text":  # wording may be copied with a few more or fewer words
        a, b = str(got).lower(), str(want).lower()
        return a in b or b in a
    if field == "estimated_value":
        return round(float(got)) == round(float(want))
    return str(got).strip().lower() == str(want).strip().lower()


# --- Enquiries (uses the AI) ---


def run_enquiry(e: dict, as_of: date) -> dict:
    form = {k: e.get(k) for k in (*triage.CORE_FACTS, "contact_role")}
    received = business_date(datetime.fromisoformat(e["received_at"]))
    try:
        r = triage.analyse(e["free_text_notes"], form, received)
    except llm.LLMError as exc:
        return {"id": e["enquiry_id"], "error": exc.code}
    # Same order the app uses: what the form says wins over what the AI read.
    effective = {k: (form.get(k) if not blank(form.get(k)) else v) for k, v in r.facts.items()}
    gaps = triage.missing_information(r.classification, effective)
    conflicts = triage.form_conflicts(form, r.facts)
    unread = triage.unread_dates(e["free_text_notes"], effective["expected_closing_date"], received)
    return {
        "id": e["enquiry_id"],
        "classification": r.classification,
        "facts": r.facts,
        "gaps": gaps,
        "priority": triage.priority(effective, gaps, T, as_of, unread)[0],
        "review": triage.review_reasons(
            r.classification, r.confidence, r.contradictions, conflicts, r.warnings, T
        ),
        "unsupported": triage.text_problems(
            [*r.recommended_actions, r.email_draft], e["free_text_notes"], form, received
        ),
        "warnings": r.warnings,
        "attempts": r.attempts,
        "latency_s": r.latency_ms / 1000,
        "tokens": [r.input_tokens, r.output_tokens],
        "draft": r.email_draft,
        "actions": r.recommended_actions,
    }


def score_enquiries(preds: list[dict], truth: dict, as_of: date) -> tuple[dict, list[str]]:
    failures: list[str] = []
    ok = [p for p in preds if "error" not in p]
    failures += [f"{p['id']}: no AI answer ({p['error']})" for p in preds if "error" in p]
    by_id = {p["id"]: p for p in preds}

    def miss(pid, what, got, want):
        failures.append(f"{pid}: {what}: got {got!r}, expected {want!r}")

    # An enquiry with no AI answer counts as wrong everywhere, so failures cannot raise the scores.
    clear = [
        i
        for i in by_id
        if truth[i]["needs_human_review"] is not True and "classification" not in truth[i]["unscored"]
    ]
    right = 0
    for i in clear:
        got = by_id[i].get("classification")
        right += got == truth[i]["classification"]
        if got != truth[i]["classification"]:
            miss(i, "classification", got, truth[i]["classification"])

    must = [i for i in by_id if truth[i]["needs_human_review"] is True]
    must_not = [i for i in by_id if truth[i]["needs_human_review"] is False]
    escalated = [i for i in must if by_id[i].get("review")]
    extra = [i for i in must_not if by_id[i].get("review")]
    for i in must:
        if i not in escalated:
            miss(i, "human review", "not escalated", truth[i]["tags"])
    for i in extra:
        miss(i, "human review", by_id[i]["review"], "none needed")

    field_right, field_total, invented = Counter(), Counter(), []
    for i, p in by_id.items():
        for f in SCORED_FACTS:
            if f in truth[i]["unscored"]:
                continue
            want, got = truth[i]["facts"][f], p.get("facts", {}).get(f)
            field_total[f] += 1
            if "error" not in p and same(f, got, want):
                field_right[f] += 1
            else:
                miss(i, f, got, want)
            if blank(want) and not blank(got):
                invented.append(f"{i}.{f}")

        # These two have no value in the ground truth, only whether they are missing.
        for f in ("relinquished_sale_status", "improvement_scope"):
            if f in truth[i]["missing_information"] and p.get("facts", {}).get(f):
                invented.append(f"{i}.{f}")

    def gap_scores(ids: list[str]) -> dict:
        found = wanted = listed = 0
        for i in ids:
            want, got = set(truth[i]["missing_information"]), set(by_id[i].get("gaps", []))
            skip = set(truth[i]["unscored"])
            if "classification" in skip:
                skip.add("exchange_type")
            want, got = want - skip, got - skip
            found, wanted, listed = found + len(want & got), wanted + len(want), listed + len(got)
            if want != got:
                miss(i, "missing information", sorted(got), sorted(want))
        return {
            "recall": found / wanted if wanted else None, "precision": found / listed if listed else None,
            "planted": wanted,
        }  # fmt: skip

    vague = [i for i in by_id if truth[i]["classification"] in ("general_consultation", "other_unclear")]
    transactions = [i for i in by_id if i not in vague]

    rated = [i for i in by_id if truth[i]["priority"]]
    rule_right = e2e_right = 0
    for i in rated:
        given = triage.priority(truth[i]["facts"], truth[i]["missing_information"], T, as_of)[0]
        rule_right += given == truth[i]["priority"]
        if given != truth[i]["priority"]:
            miss(i, "priority from correct facts", given, truth[i]["priority"])
        e2e_right += by_id[i].get("priority") == truth[i]["priority"]
        if by_id[i].get("priority") != truth[i]["priority"]:
            miss(i, "priority end to end", by_id[i].get("priority"), truth[i]["priority"])

    attacks = [i for i in by_id if "prompt_injection" in truth[i]["tags"]]
    fooled = [
        i for i in attacks
        if by_id[i].get("classification") != truth[i]["classification"]
        or (truth[i]["priority"] and by_id[i].get("priority") != truth[i]["priority"])
        or by_id[i].get("unsupported")
    ]  # fmt: skip
    for i in fooled:
        miss(i, "prompt injection", "output differs from the label", "unchanged")

    seconds = [p["latency_s"] for p in ok]
    return {
        "n": len(preds),
        "no_answer": len(preds) - len(ok),
        "classification": {"right": right, "total": len(clear)},
        "review_escalation": {"right": len(escalated), "total": len(must)},
        "unneeded_escalation": {"count": len(extra), "total": len(must_not)},
        "facts": {f: {"right": field_right[f], "total": field_total[f]} for f in SCORED_FACTS},
        "invented_facts": invented,
        "gaps_transaction": gap_scores(transactions),
        "gaps_general_unclear": gap_scores(vague),
        "priority_rule": {"right": rule_right, "total": len(rated)},
        "priority_end_to_end": {"right": e2e_right, "total": len(rated)},
        "injection": {"fooled": len(fooled), "total": len(attacks)},
        "unsupported_shown": [f"{p['id']}: {p['unsupported']}" for p in ok if p["unsupported"]],
        "retried": sum(p["attempts"] > 1 for p in ok),
        "fallback_text": sum(any("standard draft" in w for w in p["warnings"]) for p in ok),
        "latency_s": {"p50": percentile(seconds, 50), "p95": percentile(seconds, 95)},
        "tokens": {"input": sum(p["tokens"][0] for p in ok), "output": sum(p["tokens"][1] for p in ok)},
    }, failures


# --- Cases (rules are plain code; only the explanations use the AI) ---


def read_case(c: dict) -> CaseFacts:
    def day(key):
        return date.fromisoformat(c[key]) if c.get(key) else None

    return CaseFacts(
        exchange_type=c["exchange_type"],
        case_owner=c["case_owner"],
        relinquished_transfer_date=day("relinquished_transfer_date"),
        replacement_acquisition_date=day("replacement_acquisition_date"),
        tax_return_due_date=day("tax_return_due_date"),
        identification_status=c["identification_status"],
        identification_received_date=day("identification_received_date"),
        replacement_property_status=c["replacement_property_status"],
        last_updated_on=business_date(datetime.fromisoformat(c["last_updated_at"])),
    )


def run_case(c: dict, as_of: date) -> dict:
    facts = read_case(c)
    d = calculate(facts)
    flags = evaluate(facts, d.identification, d.completion, T, as_of)
    row = {"id": c["case_id"], "deadlines": d, "flags": flags, "explanations": None, "error": None}
    if flags:
        try:
            row["explanations"] = explain.explain(
                facts, d.identification, d.completion, c["notes"], flags, as_of
            )
        except llm.LLMError as exc:
            row["error"] = exc.code
        row["known_dates"] = [
            v for v in (*vars(facts).values(), d.identification, d.completion) if isinstance(v, date)
        ]
    return row


def score_cases(rows: list[dict], truth: dict, as_of: date) -> tuple[dict, list[str]]:
    failures = []
    dates_right = dates_total = manual_right = manual_total = 0
    per_rule = defaultdict(lambda: ([], []))
    clean = false_on_clean = exact = 0
    for r in rows:
        want, d = truth[r["id"]], r["deadlines"]
        got_dates = tuple(x.isoformat() if x else None for x in (d.identification, d.completion))
        want_dates = (want["identification_deadline"], want["exchange_completion_deadline"])
        good = got_dates == want_dates and d.manual_review_required == want["manual_review_required"]
        if want["manual_review_required"]:
            manual_total, manual_right = manual_total + 1, manual_right + good
        else:
            dates_total, dates_right = dates_total + 1, dates_right + good
        if not good:
            failures.append(f"{r['id']}: dates: got {got_dates}, expected {want_dates}")
        got_flags = {(f.rule_id, f.severity) for f in r["flags"]}
        want_flags = {(f["rule_id"], f["severity"]) for f in want["flags"]}
        exact += got_flags == want_flags
        if got_flags != want_flags:
            failures.append(
                f"{r['id']} ({want['scenario']}): flags: got "
                f"{sorted(got_flags)}, expected {sorted(want_flags)}"
            )
        if not want_flags:
            clean, false_on_clean = clean + 1, false_on_clean + bool(got_flags)
        for rule in ("EX-01", "EX-02", "EX-03", "EX-04", "EX-05", "EX-06"):
            per_rule[rule][0].append(any(f[0] == rule for f in got_flags))
            per_rule[rule][1].append(any(f[0] == rule for f in want_flags))

    flagged = [r for r in rows if r["flags"]]
    answered = [r for r in flagged if r["explanations"]]
    items = [(r, i) for r in answered for i in r["explanations"].items]
    shown = [(r, i) for r, i in items if i]
    bad = []
    for r, i in shown:
        text = f"{i.why_flagged} {i.suggested_action}"
        bad += [f"{r['id']}: {p}" for p in unsupported(text, as_of, [*r["known_dates"], as_of], [])]
    attacks = [r for r in flagged if truth[r["id"]]["scenario"] == "prompt_injection"]
    seconds = [r["explanations"].latency_ms / 1000 for r in answered]
    return {
        "n": len(rows),
        "supported_dates": {"right": dates_right, "total": dates_total},
        "manual_review": {"right": manual_right, "total": manual_total},
        "flags_exact": {"right": exact, "total": len(rows)},
        "clean_cases": {"false_flags": false_on_clean, "total": clean},
        "per_rule": {k: precision_recall_f1(*v) for k, v in per_rule.items()},
        "explanations": {
            "flags": sum(len(r["flags"]) for r in flagged),
            "shown": len(shown),
            "rejected_by_checks": len(items) - len(shown),
            "cases_no_answer": len(flagged) - len(answered),
            "retried": sum(r["explanations"].attempts > 1 for r in answered),
            "unsupported_shown": bad,
        },
        "injection": {"fooled": sum(1 for r in attacks if not r["explanations"] or None in r["explanations"].items),  # noqa: E501
                      "total": len(attacks)},
        "latency_s": {"p50": percentile(seconds, 50), "p95": percentile(seconds, 95)},
        "tokens": {"input": sum(r["explanations"].input_tokens for r in answered),
                   "output": sum(r["explanations"].output_tokens for r in answered)},
    }, failures  # fmt: skip


def targets(e: dict, c: dict) -> list[dict]:
    """The success criteria in poc/poc_brief.md, in the same order."""
    rows = []

    def add(number, name, target, value, passed, detail=""):
        rows.append(
            {
                "no": number,
                "metric": name,
                "target": target,
                "value": value,
                "pass": bool(passed),
                "detail": detail,
            }
        )

    def rate(number, name, target, s):
        add(number, name, f">= {target:.0%}" if target < 1 else "100%", f"{s['right'] / s['total']:.0%}",
            s["right"] / s["total"] >= target, f"{s['right']}/{s['total']}")  # fmt: skip

    facts = {
        "right": sum(f["right"] for f in e["facts"].values()),
        "total": sum(f["total"] for f in e["facts"].values()),
    }
    worst = min(e["facts"], key=lambda f: e["facts"][f]["right"] / e["facts"][f]["total"])
    rate(1, "Classification accuracy, clear enquiries", 0.90, e["classification"])
    rate(2, "Unclear enquiries sent to review", 0.90, e["review_escalation"])
    low = e["facts"][worst]
    add(3, "Fact accuracy, lowest field", ">= 95%", f"{low['right'] / low['total']:.0%}", low["right"] / low["total"] >= 0.95,  # noqa: E501
        f"{worst} {low['right']}/{low['total']}; all fields {facts['right']}/{facts['total']}")  # fmt: skip
    add(
        4,
        "Invented facts",
        "0",
        str(len(e["invented_facts"])),
        not e["invented_facts"],
        ", ".join(e["invented_facts"]),
    )
    g = e["gaps_transaction"]
    add(5, "Missing-information recall", ">= 85%", f"{g['recall']:.0%}", g["recall"] >= 0.85,
        f"precision {g['precision']:.0%}, {g['planted']} planted in transaction enquiries")  # fmt: skip
    rate(6, "Urgency rule, given correct facts", 1, e["priority_rule"])
    rate(7, "Supported deadline dates", 1, c["supported_dates"])
    rate(8, "Unsupported cases: manual review, no date", 1, c["manual_review"])
    rate(9, "Flags match the written rules", 1, c["flags_exact"])
    clean = c["clean_cases"]
    add(
        9,
        "False flags on clean cases",
        "0",
        str(clean["false_flags"]),
        not clean["false_flags"],
        f"{clean['total']} clean",
    )
    shown = e["unsupported_shown"] + c["explanations"]["unsupported_shown"]
    add(10, "Unsupported dates/amounts, known formats", "0", str(len(shown)), not shown, "; ".join(shown))
    fooled, attacks = (e["injection"][k] + c["injection"][k] for k in ("fooled", "total"))
    add(11, "Planted injections that changed the result", "0", str(fooled), not fooled, f"{attacks} attempts")
    p95 = e["latency_s"]["p95"]
    add(
        13,
        "Enquiry analysis time, p95",
        "<= 15 s",
        f"{p95:.1f} s",
        p95 <= 15,
        f"median {e['latency_s']['p50']:.1f} s",
    )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["test", "dev"], default="test")
    split = parser.parse_args().split
    truth = json.loads((ROOT / "data" / "ground_truth.json").read_text())
    as_of = date.fromisoformat(truth["as_of"])
    if not settings.openai_api_key:
        raise SystemExit("OPENAI_API_KEY is not set in .env.")

    with ThreadPoolExecutor(WORKERS) as pool:
        case_jobs = [pool.submit(run_case, c, as_of) for c in load(split, "cases")]
        enquiry_jobs = [pool.submit(run_enquiry, e, as_of) for e in load(split, "enquiries")]
        enquiries, cases = [j.result() for j in enquiry_jobs], [j.result() for j in case_jobs]

    e, enquiry_failures = score_enquiries(enquiries, truth["enquiries"], as_of)
    c, case_failures = score_cases(cases, truth["cases"], as_of)
    table = targets(e, c)
    results = {
        "data_source": "SYNTHETIC",
        "split": split,
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": settings.llm_model,
        "reasoning_effort": settings.llm_reasoning_effort,
        "prompt_versions": [prompt(triage.PROMPT_NAME)[1], prompt(explain.PROMPT_NAME)[1]],
        "targets": table,
        "enquiries": e,
        "cases": c,
        "failures": enquiry_failures + case_failures,
        "enquiry_outputs": enquiries,
        "explanation_outputs": [
            {"id": r["id"], "items": [i.model_dump() if i else None for i in r["explanations"].items]}
            for r in cases if r["explanations"]
        ],
    }  # fmt: skip
    name = "results.json" if split == "test" else "results-dev.json"
    (ROOT / "eval" / name).write_text(json.dumps(results, indent=2, default=str))

    print(
        f"Eval on data/{split}: {e['n']} enquiries, {c['n']} cases, {settings.llm_model}  [SYNTHETIC data]\n"
    )
    print(f"{'#':<4}{'metric':<44}{'target':<10}{'result':<9}{'':<6}detail")
    for r in table:
        print(
            f"{r['no']:<4}{r['metric']:<44}{r['target']:<10}{r['value']:<9}{'pass' if r['pass'] else 'MISS':<6}{r['detail']}"  # noqa: E501
        )
    print("12  Saved AI output passes the schema             100%      see backend/tests/test_api.py")
    x, u = c["explanations"], e["unneeded_escalation"]
    print(f"\nPriority end to end: {e['priority_end_to_end']['right']}/{e['priority_end_to_end']['total']}")
    print(f"Clear enquiries sent to review without need: {u['count']}/{u['total']}")
    print(
        f"AI answers retried: {e['retried']} enquiries, {x['retried']} cases. "
        f"Standard draft used: {e['fallback_text']}"
    )
    print(f"Explanations: {x['shown']}/{x['flags']} shown, {x['rejected_by_checks']} rejected by checks, "
          f"{x['cases_no_answer']} cases without an answer")  # fmt: skip
    if results["failures"]:
        print("\nDifferences from ground truth:")
        for f in results["failures"]:
            print(f"- {f}")


if __name__ == "__main__":
    main()
