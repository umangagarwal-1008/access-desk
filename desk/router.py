"""Router: one structured-output call that decides which specialists run and in what order, or need_info."""
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from desk.agents.loop import request_text
from desk.llm import make_llm
from desk.prompts import load_prompt
from desk.settings import get_settings


class RouterChoice(BaseModel):
    specialists: list[Literal["policy", "risk"]]    # in the order they should run
    need_info: bool                                 # the justification is missing or unclear
    question: str                                   # what the requester must add (empty unless need_info)
    reason: str


def router_node(state: dict, data_dir: str | None) -> dict:
    """Ask the model for a route, then bound it: each specialist once, at most max_hops."""
    s = get_settings()
    system = load_prompt("router").render(max_hops=s.limits.max_hops)
    choice = make_llm().with_structured_output(RouterChoice).invoke(
        [SystemMessage(system), HumanMessage(request_text({"request": state["request"], "facts": state.get("facts")}))])
    plan = [] if choice.need_info else list(dict.fromkeys(choice.specialists))[: s.limits.max_hops]
    route = {**choice.model_dump(), "plan": plan}
    return {"router": route, "trace": [{"step": "router", **route}]}
