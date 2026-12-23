"""Policy agent: writes its own searches over the policy, judges whether they are enough, reports the rules."""
from langchain_core.tools import tool
from pydantic import BaseModel

from desk.agents.loop import finish, request_text, run_tool_loop
from desk.prompts import load_prompt
from desk.settings import get_settings
from desk.tools.policy_search import get_index, search_policy


class PolicyFinding(BaseModel):
    rule_ids: list[str]        # rules the agent relies on; code keeps only those a search returned
    how_they_apply: str        # what the rules say about this request
    enough_evidence: bool      # the agent's own judgement that the rules cover the request


def policy_node(state: dict, data_dir: str | None) -> dict:
    """Search, judge, search again if needed (at most max_searches), then report."""
    s = get_settings()
    index = get_index(data_dir)

    @tool
    def policy_search(query: str) -> dict:
        """Search the access policy. Write a query in your own words; returns the best matching policy paragraphs."""
        return search_policy(index, query)

    system = load_prompt("policy_agent").render(max_searches=s.limits.max_searches, today=s.today)
    messages, calls = run_tool_loop(system, request_text(state), [policy_search], s.limits.max_searches)
    finding = finish(messages, PolicyFinding)
    returned: dict[str, str] = {}
    for c in calls:
        for chunk in c["result"].get("chunks", []):
            if chunk["rule_id"]:
                returned[chunk["rule_id"]] = (returned.get(chunk["rule_id"], "") + "\n" + chunk["text"]).strip()
    kept = [r for r in dict.fromkeys(finding.rule_ids) if r in returned]
    out = {**finding.model_dump(), "rule_ids": kept}
    return {"policy": {"finding": out}, "returned_rules": returned, "done": ["policy"],
            "trace": [{"step": "policy", "calls": calls, "finding": out}]}
