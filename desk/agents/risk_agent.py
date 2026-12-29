"""Risk-and-context agent: judges whether the work needs the access, and looks further only where the facts stop."""
from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel

from desk.agents.loop import finish, request_text, run_tool_loop
from desk.prompts import load_prompt
from desk.settings import get_settings
from desk.tools import load_world
from desk.tools.lookups import access_history, requester_tickets


class RiskFinding(BaseModel):
    notes: list[str]                                              # what the lookups added to the facts
    need_for_access: Literal["needed", "lower_level_enough", "not_needed", "unclear"]   # does the work need this system and level
    data_use: Literal["stays_internal", "may_leave_company", "leaves_company"]           # does the data stay in the company
    ticket_supports_request: Literal["yes", "partly", "no", "no_ticket"]
    red_flags: list[str]                                          # anything an approver should look at twice
    summary: str


def risk_node(state: dict, data_dir: str | None) -> dict:
    """Choose any further lookups (at most max_tool_calls), then report the judgements and the red flags."""
    s, world = get_settings(), load_world(data_dir)

    request = state["request"]

    @tool
    def history() -> dict:
        """The requester's access history: past grants, denials and removals, on every system."""
        return access_history(world, request["requester_id"])

    @tool
    def other_tickets() -> dict:
        """The other tickets the requester has opened (not the cited one): summary, status, type and age."""
        return requester_tickets(world, request["requester_id"], request["cited_ticket"])

    system = load_prompt("risk_agent").render(max_tool_calls=s.limits.max_tool_calls, today=s.today)
    messages, calls = run_tool_loop(system, request_text(state), [history, other_tickets], s.limits.max_tool_calls)
    finding = finish(messages, RiskFinding).model_dump()
    return {"risk": {"finding": finding}, "done": ["risk"],
            "trace": [{"step": "risk", "calls": calls, "finding": finding}]}
