"""The graph: router, then the specialists it chose in its order, then the decision. No saved state yet."""
from functools import lru_cache

from langgraph.graph import END, StateGraph

from desk.agents.decision import decision_node
from desk.agents.policy_agent import policy_node
from desk.agents.risk_agent import risk_node
from desk.router import router_node
from desk.settings import get_settings
from desk.state import DeskState


def safe(name: str, node):
    """Wrap a node so that a failure is recorded in the state instead of stopping the run."""
    def run(state: dict, config) -> dict:
        try:
            return node(state, config["configurable"].get("data_dir"))
        except Exception as exc:                      # only the error class is kept: messages may hold URLs
            return {"error": f"{name}: {type(exc).__name__}", "done": [name], "trace": [{"step": name, "error": type(exc).__name__}]}
    return run


def next_step(state: dict) -> str:
    """The conditional edge: the next specialist in the router's plan, else the decision."""
    plan = state.get("router", {}).get("plan", [])
    waiting = [name for name in plan if name not in state.get("done", [])]
    if state.get("error") or not waiting or len(state.get("done", [])) >= get_settings().limits.max_hops:
        return "decision"
    return waiting[0]


@lru_cache
def get_graph(checkpointer=None):
    """Compile once. A later session passes a checkpointer here; nothing else changes."""
    g = StateGraph(DeskState)
    for name, node in [("router", router_node), ("policy", policy_node), ("risk", risk_node), ("decision", decision_node)]:
        g.add_node(name, safe(name, node))
    g.set_entry_point("router")
    for name in ("router", "policy", "risk"):
        g.add_conditional_edges(name, next_step, ["policy", "risk", "decision"])
    g.add_edge("decision", END)
    return g.compile(checkpointer=checkpointer)
