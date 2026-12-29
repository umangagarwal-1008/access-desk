"""Policy agent: writes its own searches over the policy, judges whether they are enough, reports the rules."""
from langchain_core.tools import tool
from pydantic import BaseModel

from desk.agents.loop import finish, request_text, run_tool_loop
from desk.facts import rule_applies
from desk.prompts import load_prompt
from desk.settings import get_settings
from desk.tools.policy_search import get_index, search_policy


class PolicyFinding(BaseModel):
    rule_ids: list[str]        # rules the agent relies on; code keeps only those a search returned
    how_they_apply: str        # what each rule requires and which facts meet it; no view on the justification, no label
    enough_evidence: bool      # the agent's own judgement that the rules found cover the request (not that the request is good)


def policy_node(state: dict, data_dir: str | None) -> dict:
    """Search, judge, search again if needed (at most max_searches), then report."""
    s = get_settings()
    index = get_index(data_dir)

    @tool
    def policy_search(query: str) -> dict:
        """Search the access policy. Write a query in your own words; returns the best matching policy paragraphs."""
        return search_policy(index, query)

    system = load_prompt("policy_agent").render(max_searches=s.limits.max_searches, today=s.today)
    messages, calls = run_tool_loop(system, request_text(state), [policy_search], s.limits.max_searches,
                                    fail_step=True)    # a decision must not rest on a search that failed
    finding = finish(messages, PolicyFinding)
    paragraphs: dict[str, dict[str, None]] = {}          # rule ID -> its paragraphs, each once, in the order found
    for c in calls:
        for chunk in c["result"].get("chunks", []):
            if chunk["rule_id"]:
                paragraphs.setdefault(chunk["rule_id"], {})[chunk["text"]] = None
    returned = {rule: "\n".join(texts) for rule, texts in paragraphs.items()}
    cited = [r for r in dict.fromkeys(finding.rule_ids) if r in returned]
    kept = [r for r in cited if state.get("facts") and rule_applies(r, state["facts"])]
    dropped = [r for r in cited if r not in kept]
    out = {**finding.model_dump(), "rule_ids": kept, "dropped_as_not_applicable": dropped}
    if dropped:                # the agent's explanation leaned on a rule whose condition is false, so it goes no further
        out["how_they_apply"] = f"Removed by code: the explanation relied on {', '.join(dropped)}, which the facts rule out."
    return {"policy": {"finding": out}, "returned_rules": returned, "done": ["policy"],
            "trace": [{"step": "policy", "calls": calls, "finding": out}]}
