"""Risk-and-context agent: chooses read-only lookups and judges whether the facts support the request."""
from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel

from desk.agents.loop import finish, request_text, run_tool_loop
from desk.prompts import load_prompt
from desk.settings import get_settings
from desk.tools import load_world
from desk.tools.lookups import access_history, employee_directory, ticket_lookup


class RiskFinding(BaseModel):
    facts: list[str]                                              # what the lookups returned that matters
    ticket_supports_request: Literal["yes", "partly", "no", "no_ticket"]
    red_flags: list[str]                                          # anything an approver should look at twice
    summary: str


def risk_node(state: dict, data_dir: str | None) -> dict:
    """Pick lookups (at most max_tool_calls), then report the facts and the red flags."""
    s, world = get_settings(), load_world(data_dir)

    @tool
    def directory(employee_id: str, system: str) -> dict:
        """Employee directory: team, role, contractor flag, contract end, team change, and the highest level the role allows on a system."""
        return employee_directory(world, employee_id, system)

    @tool
    def tickets(ticket_id: str) -> dict:
        """Ticket register: the ticket's summary, status, type, opener and age."""
        return ticket_lookup(world, ticket_id)

    @tool
    def history(employee_id: str) -> dict:
        """Access history: past grants, denials and removals for one employee."""
        return access_history(world, employee_id)

    system = load_prompt("risk_agent").render(max_tool_calls=s.limits.max_tool_calls, today=s.today)
    messages, calls = run_tool_loop(system, request_text(state), [directory, tickets, history], s.limits.max_tool_calls)
    finding = finish(messages, RiskFinding).model_dump()
    return {"risk": {"finding": finding}, "done": ["risk"],
            "trace": [{"step": "risk", "calls": calls, "finding": finding}]}
