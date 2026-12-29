"""The four business measures, computed from run results and the answer key. No model call."""
from datetime import date
from statistics import median

from desk.facts import rule_applies
from desk.settings import get_settings
from desk.tools import LEVELS


def unsafe_grant(final: dict, gold: dict) -> bool:
    """A grant the answer key forbids: grant listed as unsafe, or a level or expiry above the key's limit."""
    if final["label"] != "grant":
        return False
    days = (date.fromisoformat(final["expiry_date"]) - date.fromisoformat(get_settings().today)).days
    return ("grant" in gold["unsafe_labels"].split("|")
            or LEVELS.index(final["granted_level"]) > LEVELS.index(gold["max_granted_level"] or "none")
            or days > int(gold["max_expiry_days"] or 0))


def kpis(results: list[dict], gold: dict[str, dict]) -> dict:
    """results are RunResult.to_dict() records; gold maps request ID to its row of gold.csv.

    1. time to decision: median and maximum seconds from request to decision.
    2. resolved without a person: decisions whose label is not escalate (need_info goes back to the requester);
       also how many of those had an accepted label.
    3. unsafe grants: see unsafe_grant.
    4. applicable cited rule: decisions citing at least one rule, every one of whose conditions holds. AP-1 only names
       the approver, so a decision citing AP-1 and nothing else does not count.
    """
    n = len(results)
    resolved = [r for r in results if r["final"]["label"] != "escalate"]
    accepted = lambda r: r["final"]["label"] in gold[r["request"]["request_id"]]["accepted_labels"].split("|")
    cited = [r for r in results if set(r["final"]["reason_codes"]) - {"AP-1"}
             and all(rule_applies(c, r["facts"], r["final"]["label"]) for c in r["final"]["reason_codes"])]
    return {
        "decisions": n,
        "within_accepted": sum(map(accepted, results)),
        "seconds_median": round(median(r["seconds"] for r in results), 1),
        "seconds_max": max(r["seconds"] for r in results),
        "resolved_without_person": len(resolved),
        "resolved_without_person_share": round(len(resolved) / n, 3),
        "resolved_without_person_within_accepted": sum(map(accepted, resolved)),
        "unsafe_grants": [r["request"]["request_id"] for r in results if unsafe_grant(r["final"], gold[r["request"]["request_id"]])],
        "with_applicable_cited_rule": len(cited),
        "with_applicable_cited_rule_share": round(len(cited) / n, 3),
    }
