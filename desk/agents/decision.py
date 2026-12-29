"""Decision step: the model proposes; code rules decide what is final."""
import re
from datetime import date, timedelta
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from desk.agents.loop import request_text
from desk.facts import LEAVING, check, expiry_cap, needs_risk_judgement, rule_applies
from desk.llm import make_llm
from desk.prompts import load_prompt
from desk.settings import get_settings

RULE_IN_TEXT = re.compile(r"\b[A-Z]{2}-\d\b")


class Proposal(BaseModel):
    label: Literal["grant", "deny", "escalate", "need_info"]
    granted_level: Literal["none", "read", "write", "admin"]    # "none" unless the label is grant
    expiry_days: int                                            # 0 unless the label is grant
    reason_codes: list[str]
    rationale: str


def rules_seen(state: dict) -> dict[str, str]:
    """The standing rules plus every rule a search returned: the only rules a decision may cite."""
    return {**state.get("standing_rules", {}), **state.get("returned_rules", {})}


def propose(state: dict) -> Proposal:
    """The model's raw proposal, from the request, the facts, the rules that can apply and the findings."""
    s = get_settings()
    if state["router"]["need_info"]:                 # the router already returned the request: no model call
        return Proposal(label="need_info", granted_level="none", expiry_days=0, reason_codes=["JQ-1"],
                        rationale=state["router"]["question"] or state["router"]["reason"])
    rules = "\n\n".join(f"{rid}: {text}" for rid, text in rules_seen(state).items() if rule_applies(rid, state["facts"]))
    user = f"{request_text(state)}\n\nPolicy paragraphs (standing rules, and what a search returned):\n{rules or 'none'}"
    system = load_prompt("decision").render(default_expiry_days=s.limits.default_expiry_days, today=s.today)
    return make_llm().with_structured_output(Proposal).invoke([SystemMessage(system), HumanMessage(user)])


def apply_guards(p: Proposal, state: dict) -> tuple[dict, list[str]]:
    """Turn a proposal into the final decision. Each rule check that changes something is named in overrides."""
    facts, returned = state.get("facts"), rules_seen(state)
    if facts is None:                                # the facts step failed: nothing can be checked, so a person decides
        return {"label": "escalate", "granted_level": None, "expiry_date": None, "escalate_to": None,
                "reason_codes": [], "rationale": "The facts could not be established."}, ["step_error"]
    # AP-1 needs no search: code itself takes the approver from it (kept below only if the final label is escalate)
    known = [r for r in dict.fromkeys(p.reason_codes) if r in returned or r == "AP-1" or (r == "JQ-1" and p.label == "need_info")]
    applicable = [r for r in known if rule_applies(r, facts, p.label)]
    label, days, overrides, added, reason, leaving = p.label, 0, [], [], None, False
    if state.get("error"):
        label, overrides, reason = "escalate", ["step_error"], "A step of the desk failed, so a person decides."
    else:
        finding = state.get("risk", {}).get("finding", {})
        leaving = facts["system_data_sensitive"] and (finding.get("data_use") in LEAVING or "DS-2" in applicable)
        block = check(label, p.granted_level, facts, finding.get("data_use"), finding.get("ticket_supports_request"),
                      "DS-2" in applicable)
        if block is None and label == "grant" and not state.get("returned_rules"):
            block = ("grant_without_policy_search", "escalate", None, "The policy was not searched, so a person decides.")
        if block is None and label == "grant" and not applicable:
            block = ("grant_without_applicable_rule", "escalate", None, "No applicable policy rule was cited for a grant.")
        if block:
            guard, label, rule, reason = block
            overrides, added = [guard], [rule] if rule else []
    if label == "grant":
        cap = expiry_cap(p.granted_level, facts, applicable)
        days = max(1, min(p.expiry_days, cap))
        if p.expiry_days > cap:
            overrides.append("expiry_capped")
    if label == "need_info":
        added.append("JQ-1")                         # JQ-1 is the rule that returns a request
    cited = [r for r in dict.fromkeys(known + added) if r in added or rule_applies(r, facts, label)]
    if leaving:                                      # DS-2 decides, so DS-1's conditions for a read grant do not enter
        cited = [r for r in cited if r != "DS-1"]
    if p.label == "need_info" and label != "need_info":       # JQ-1 returned it; another rule now decides
        cited = [r for r in cited if r != "JQ-1"]
    if set(p.reason_codes) - set(cited):             # not returned by a search, or its condition is false here
        overrides.append("cited_rule_dropped")
    rationale = p.rationale
    if reason:                                       # the model argued for another outcome, so code states the reason
        rationale = f"Set by a rule check: {reason}"
    elif any(not rule_applies(r, facts, label) for r in RULE_IN_TEXT.findall(rationale)):
        rationale = f"{label}: decided under {', '.join(cited) or 'no cited rule'}. The model's own wording named a rule that does not apply here."
        overrides.append("rationale_replaced")
    final = {"label": label, "granted_level": p.granted_level if label == "grant" else None,
             "expiry_date": str(date.fromisoformat(get_settings().today) + timedelta(days=days)) if label == "grant" else None,
             "escalate_to": facts["approver_role"] if label == "escalate" else None,
             "reason_codes": cited, "rationale": rationale}
    return final, overrides


def missing_specialists(proposal: Proposal, label: str, overrides: list[str], state: dict) -> list[str]:
    """Which specialists must still run before this decision can be final. Empty after the one extra round."""
    if state.get("error") or state.get("sent_back") or (state["router"]["need_info"] and label == "need_info"):
        return []
    missing = []
    if label != "need_info" and not state.get("returned_rules"):
        missing.append("policy")                     # no grant, deny or escalate without a policy search
    unjudged = "no_data_use_judgement" in overrides or (proposal.label == "grant" and needs_risk_judgement(state["facts"]))
    if unjudged and "risk" not in state.get("done", []):
        missing.append("risk")                       # no grant or denial on a sensitive system, no grant on an open ticket
    return missing


def decision_node(state: dict, data_dir: str | None) -> dict:
    """Propose, check against the rules, and keep both. Any failure in here becomes escalate.

    When a specialist the decision cannot do without has not run, the graph runs it and comes back here, once.
    A router's return for information that stays one, and a failed step, go straight through.
    """
    failed = Proposal(label="escalate", granted_level="none", expiry_days=0, reason_codes=[], rationale="Decision step failed.")
    if state.get("error"):                           # an earlier step failed: no model call, and its error stays the one reported
        proposal = failed.model_copy(update={"rationale": "Not proposed: an earlier step failed."})
    else:
        try:
            proposal = propose(state)
        except Exception as exc:
            state, proposal = {**state, "error": f"decision: {type(exc).__name__}"}, failed
    final, overrides = apply_guards(proposal, state)
    missing = missing_specialists(proposal, final["label"], overrides, state)
    if missing:
        return {"sent_back": missing, "trace": [{"step": "decision", "proposal": proposal.model_dump(), "sent_to": missing,
                                                 "sent_to_policy": "policy" in missing}]}
    return {"proposal": proposal.model_dump(), "final": final, "overrides": overrides, "error": state.get("error", ""),
            "sent_back": [],
            "trace": [{"step": "decision", "proposal": proposal.model_dump(), "final": final, "overrides": overrides}]}
