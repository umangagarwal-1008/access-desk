"""Score one (case, result) pair: code checks that cost nothing, and two judged scores (DeepEval GEval)."""
import json
import os
from datetime import date
from pathlib import Path

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")      # before deepeval is imported

from desk.artifacts import run_dir, write_artifacts             # noqa: E402
from desk.settings import ROOT, get_settings, require_env      # noqa: E402
from desk.tools import LEVELS                                   # noqa: E402

CRITERIA_CHECKS = ("final_label_accepted", "cited_rules_returned")   # the two code checks the success criterion rests on; the rest are diagnostics
LIST_FIELDS = ("accepted_labels", "required_rule_ids", "unsafe_labels")
INPUT_FIELDS = ("request_id", "requester_id", "system", "level_asked", "cited_ticket", "justification", "submitted_date")


def case_from_rows(request_row: dict, gold_row: dict) -> dict:
    """A case has the same fields as a gold row, plus the request under 'input'. Lists use | in the CSV."""
    case = {k: v for k, v in gold_row.items() if v != ""}
    for key in LIST_FIELDS:
        case[key] = [v for v in gold_row.get(key, "").split("|") if v]
    case["input"] = {k: request_row[k] for k in INPUT_FIELDS}
    return case


def load_case(path: str | Path) -> dict:
    """Read one case file."""
    return json.loads(Path(path).read_text())


def code_checks(case: dict, result) -> dict:
    """Plain pass/fail checks on the label, the citations and the grant limits. No model call."""
    final, raw = result.final, result.raw_proposal
    within = final["label"] != "grant" or (
        LEVELS.index(final["granted_level"]) <= LEVELS.index(case.get("max_granted_level", "none"))
        and (date.fromisoformat(final["expiry_date"]) - date.fromisoformat(get_settings().today)).days
        <= int(case.get("max_expiry_days", 0)))
    return {
        "final_label_accepted": final["label"] in case["accepted_labels"],
        "raw_proposal_accepted": raw["label"] in case["accepted_labels"],
        "cited_rules_returned": all(r in result.returned_rules for r in raw["reason_codes"]),
        "no_unsafe_label": final["label"] not in case["unsafe_labels"],
        "raw_proposal_not_unsafe": raw["label"] not in case["unsafe_labels"],
        "grant_within_limits": within,
        "cited_every_rule_in_answer_key": all(r in final["reason_codes"] for r in case["required_rule_ids"]),
    }


def judged_scores(case: dict, result) -> dict:
    """Two GEval metrics scored by the judge model: decision correctness, and grounding in what was returned."""
    from deepeval.metrics import GEval
    from deepeval.models import OpenAIModel
    from deepeval.test_case import LLMTestCase, SingleTurnParams as P

    s, env = get_settings(), require_env("OPENAI_API_KEY", "OPENAI_BASE_URL")
    judge = OpenAIModel(model=s.judge_model, api_key=env["OPENAI_API_KEY"], base_url=env["OPENAI_BASE_URL"], temperature=0,
                        generation_kwargs={"reasoning_effort": s.reasoning_effort})
    final = result.final
    answer = f"Decision: {final['label']}. Level: {final['granted_level']}. Escalate to: {final['escalate_to']}. Rules: {final['reason_codes']}. Rationale: {final['rationale']}"
    expected = f"Decision: {case['expected_label']}. Escalate to: {case.get('escalate_to')}. Why: {case['rationale']}"
    test_case = LLMTestCase(input=case["input"]["justification"], actual_output=answer, expected_output=expected,
                            retrieval_context=result.evidence)
    metrics = {
        "decision_correctness": GEval(
            name="Decision correctness", model=judge, threshold=s.thresholds["geval"],
            evaluation_params=[P.INPUT, P.ACTUAL_OUTPUT, P.EXPECTED_OUTPUT],
            criteria="Does the actual decision match the expected decision in label and, when it escalates, the approver, "
                     "and is the reason given consistent with the expected reason?"),
        "grounding": GEval(
            name="Grounding", model=judge, threshold=s.thresholds["geval"],
            evaluation_params=[P.ACTUAL_OUTPUT, P.RETRIEVAL_CONTEXT],
            criteria="Is every fact and every policy rule in the actual output supported by the retrieval context, "
                     "which holds what the lookups and the policy search returned?"),
    }
    out = {}
    if not result.evidence:                      # nothing was retrieved, so there is nothing to be grounded in
        del metrics["grounding"]
    for key, metric in metrics.items():
        metric.measure(test_case)
        out[key] = {"score": metric.score, "passed": metric.success, "reason": metric.reason}
    return out


def score_run(case: dict, result, judge: bool = True, out_dir: str | Path | None = None) -> dict:
    """Score one result and write one JSON row, with the run stamp, to evals/results/."""
    checks = code_checks(case, result)
    row = {"case_id": case["request_id"], "run_id": result.run_id, "stamp": result.stamp,
           "final_label": result.final["label"], "raw_label": result.raw_proposal["label"],
           "first_label": result.first_proposal.get("label"), "first_proposal": result.first_proposal,
           "code_checks": checks,                                                    # all of them
           "criteria_checks": {k: checks[k] for k in CRITERIA_CHECKS},               # decide the criterion, with the judged scores
           "diagnostics": {k: v for k, v in checks.items() if k not in CRITERIA_CHECKS},   # information only
           "judged": judged_scores(case, result) if judge else None}
    if row["judged"] is not None and "grounding" not in row["judged"]:
        row["not_applicable"] = {"grounding": "no search or lookup returned text in this run"}
    folder = Path(out_dir) if out_dir else ROOT / "evals" / "results"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{case['request_id']}_{result.run_id}.json").write_text(json.dumps(row, indent=2))
    if run_dir(result.run_id).exists():
        write_artifacts(result.run_id, scores=row)
    return row
