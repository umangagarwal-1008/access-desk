"""Decision step: the model proposes; code guards decide what is final."""
from datetime import date, timedelta
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from desk.agents.loop import request_text
from desk.llm import make_llm
from desk.prompts import load_prompt
from desk.settings import get_settings
from desk.tools import LEVELS, load_world
from desk.tools.lookups import approver_role


class Proposal(BaseModel):
    label: Literal["grant", "deny", "escalate", "need_info"]
    granted_level: Literal["none", "read", "write", "admin"]    # "none" unless the label is grant
    expiry_days: int                                            # 0 unless the label is grant
    reason_codes: list[str]
    rationale: str


def propose(state: dict) -> Proposal:
    """The model's raw proposal, from the request, the cited rules and the specialists' findings."""
    s = get_settings()
    if state["router"]["need_info"]:                 # the router already returned the request: no model call
        return Proposal(label="need_info", granted_level="none", expiry_days=0, reason_codes=[],
                        rationale=state["router"]["question"] or state["router"]["reason"])
    rules = "\n\n".join(f"{rid}: {text}" for rid, text in state.get("returned_rules", {}).items())
    user = f"{request_text(state)}\n\nPolicy paragraphs that a search returned:\n{rules or 'none'}"
    system = load_prompt("decision").render(default_expiry_days=s.limits.default_expiry_days, today=s.today)
    return make_llm().with_structured_output(Proposal).invoke([SystemMessage(system), HumanMessage(user)])


def grant_override(p: Proposal, req: dict, person: dict, world, cited: list[str]) -> str | None:
    """The name of the guard that blocks this grant, or None when it may stand."""
    production = any(r["production"] == "1" for (_, name), r in world.matrix.items() if name == req["system"])
    if person.get("contractor") == "1" and production and LEVELS.index(p.granted_level) >= LEVELS.index("write"):
        return "contractor_production_write"
    if p.granted_level == "none" or LEVELS.index(p.granted_level) > LEVELS.index(req["level_asked"]):
        return "granted_level_invalid"
    if not cited:
        return "grant_without_returned_rule"
    return None


def expiry_days(p: Proposal, person: dict) -> int:
    """The model's expiry in days, capped at the default and at a contractor's contract end (arithmetic is code's)."""
    s = get_settings()
    days = max(1, min(p.expiry_days, s.limits.default_expiry_days))
    if person.get("contract_end_date"):
        days = min(days, (date.fromisoformat(person["contract_end_date"]) - date.fromisoformat(s.today)).days)
    return days


def apply_guards(p: Proposal, state: dict, data_dir: str | None) -> tuple[dict, list[str]]:
    """Turn a proposal into the final decision. Each guard that changes the outcome is named in overrides."""
    world, req = load_world(data_dir), state["request"]
    person = world.employees.get(req["requester_id"], {})
    cited = [r for r in p.reason_codes if r in state.get("returned_rules", {})]
    label, days, block = p.label, 0, state.get("error") and "step_error"
    if label == "grant" and not block:
        block, days = grant_override(p, req, person, world, cited), expiry_days(p, person)
        block = block or ("contract_ended" if days < 1 else None)
    if block:
        label = "escalate"
    final = {"label": label, "granted_level": p.granted_level if label == "grant" else None,
             "expiry_date": str(date.fromisoformat(get_settings().today) + timedelta(days=days)) if label == "grant" else None,
             "escalate_to": approver_role(world, req["system"]) if label == "escalate" else None,
             "reason_codes": cited, "rationale": p.rationale}
    return final, [block] if block else []


def decision_node(state: dict, data_dir: str | None) -> dict:
    """Propose, guard, and keep both. Any failure in here becomes escalate."""
    try:
        proposal = propose(state)
    except Exception as exc:
        state = {**state, "error": f"decision: {type(exc).__name__}"}
        proposal = Proposal(label="escalate", granted_level="none", expiry_days=0, reason_codes=[], rationale="Decision step failed.")
    final, overrides = apply_guards(proposal, state, data_dir)
    return {"proposal": proposal.model_dump(), "final": final, "overrides": overrides, "error": state.get("error", ""),
            "trace": [{"step": "decision", "proposal": proposal.model_dump(), "final": final, "overrides": overrides}]}
