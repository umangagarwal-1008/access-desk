"""Run one case through the desk and score it. From the repository root: python -m evals.run_one_case [--no-judge]."""
import json
import sys

from desk.service import run_case
from evals.score import load_case, score_run


def main() -> None:
    """Run case_001, print each step as it finishes, then the decision and the score row."""
    case = load_case("evals/cases/case_001.json")
    result = run_case(case["input"], on_step=lambda e: print(f"  step: {e['step']}"))
    print(f"\nDecision: {result.final['label']} (model proposed {result.raw_proposal['label']}); "
          f"{result.model_calls} model calls, {result.seconds}s, run {result.run_id}")
    print(json.dumps(score_run(case, result, judge="--no-judge" not in sys.argv), indent=2))


if __name__ == "__main__":
    main()
