"""The graph: the facts step (code), the router, then the specialists it chose in its order, then the decision
(with one extra round when the decision is proposed before the policy was searched, or a grant or denial needing the risk agent's judgement came without one). No saved state yet."""
from functools import lru_cache

from langgraph.graph import END, StateGraph

from desk.agents.decision import decision_node
from desk.agents.policy_agent import policy_node
from desk.agents.risk_agent import risk_node
from desk.router import router_node
from desk.facts import STANDING_RULES, compute_facts
from desk.settings import get_settings
from desk.state import DeskState
from desk.tools import load_world
from desk.tools.policy_search import chunk_policy


def undecided(error: str) -> dict:
    """What the decision step leaves behind when it fails itself: a person decides, and the run still ends."""
    final = {"label": "escalate", "granted_level": None, "expiry_date": None, "escalate_to": None, "reason_codes": [],
             "rationale": "The decision step failed, so a person decides."}
    proposal = {"label": "escalate", "granted_level": "none", "expiry_days": 0, "reason_codes": [], "rationale": error}
    return {"proposal": proposal, "final": final, "overrides": ["step_error"], "sent_back": []}


def safe(name: str, node):
    """Wrap a node so that a failure is recorded in the state instead of stopping the run."""
    def run(state: dict, config) -> dict:
        try:
            return node(state, config["configurable"].get("data_dir"))
        except Exception as exc:                      # only the error class is kept: messages may hold URLs
            failed = {"error": f"{name}: {type(exc).__name__}", "done": [name], "trace": [{"step": name, "error": type(exc).__name__}]}
            return {**failed, **undecided(failed["error"])} if name == "decision" else failed
    return run


def facts_node(state: dict, data_dir: str | None) -> dict:
    """Compute the facts once, so that no later step depends on a model looking one up."""
    world = load_world(data_dir)
    facts = compute_facts(state["request"], world)
    standing: dict[str, str] = {}
    for chunk in chunk_policy(world):
        if chunk.rule_id in STANDING_RULES:
            standing[chunk.rule_id] = (standing.get(chunk.rule_id, "") + "\n" + chunk.text).strip()
    return {"facts": facts, "standing_rules": standing, "trace": [{"step": "facts", "facts": facts}]}


def next_step(state: dict) -> str:
    """The conditional edge: the next specialist in the router's plan or sent for by the decision, else the decision."""
    plan = state.get("router", {}).get("plan", []) + state.get("sent_back", [])
    waiting = [name for name in plan if name not in state.get("done", [])]
    if state.get("error") or not waiting or len(state.get("done", [])) >= get_settings().limits.max_hops:
        return "decision"
    return waiting[0]


def after_decision(state: dict) -> str:
    """The one loop: to the first specialist the decision is waiting for, otherwise the run ends."""
    return state["sent_back"][0] if state.get("sent_back") else END


@lru_cache
def get_graph(checkpointer=None):
    """Compile once. A later session passes a checkpointer here; nothing else changes."""
    g = StateGraph(DeskState)
    for name, node in [("facts", facts_node), ("router", router_node), ("policy", policy_node), ("risk", risk_node), ("decision", decision_node)]:
        g.add_node(name, safe(name, node))
    g.set_entry_point("facts")
    g.add_edge("facts", "router")
    for name in ("router", "policy", "risk"):
        g.add_conditional_edges(name, next_step, ["policy", "risk", "decision"])
    g.add_conditional_edges("decision", after_decision, ["policy", "risk", END])
    return g.compile(checkpointer=checkpointer)
