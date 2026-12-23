"""The one way in: run_case(request) -> RunResult. The app, the evals and the command line all call it."""
import time
import uuid
from dataclasses import asdict, dataclass, field

from langchain_core.callbacks import BaseCallbackHandler

from desk.graph import get_graph
from desk.stamp import build_stamp
from desk.tools.policy_search import get_index


@dataclass
class RunResult:
    run_id: str
    request: dict
    final: dict                    # the label and details after the guards
    raw_proposal: dict             # what the model proposed, before the guards
    overrides: list[str]           # guards that changed the outcome
    plan: list[str]                # specialists the router chose, in order
    trace: list[dict]              # every step: router, specialists with their calls, decision
    returned_rules: dict[str, str]   # rule ID -> text, for every rule a search returned
    stamp: dict
    model_calls: int
    tokens: dict
    seconds: float
    error: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def evidence(self) -> list[str]:
        """What the tools and the policy search returned, as text, for the grounding score."""
        lines = [f"{c['tool']}({c['args']}) returned {c['result']}" for t in self.trace for c in t.get("calls", [])]
        return lines + [f"Policy {rid}: {text}" for rid, text in self.returned_rules.items()]


class Meter(BaseCallbackHandler):
    """Counts chat-model calls and tokens, and records which model answered."""

    def __init__(self):
        self.calls, self.input_tokens, self.output_tokens, self.served = 0, 0, 0, []

    def on_llm_end(self, response, **kwargs):
        self.calls += 1
        message = response.generations[0][0].message
        usage = message.usage_metadata or {}
        self.input_tokens += usage.get("input_tokens", 0)
        self.output_tokens += usage.get("output_tokens", 0)
        self.served.append(message.response_metadata.get("model_name", "unknown"))


def run_case(request: dict, on_step=None, data_dir: str | None = None) -> RunResult:
    """Decide one request. on_step(entry) is called for each step as it finishes; data_dir overrides settings."""
    start, meter = time.time(), Meter()
    get_index(data_dir)                                    # builds the policy index the first time, then cached
    state, seen = {"request": request, "done": [], "trace": []}, 0
    config = {"callbacks": [meter], "configurable": {"data_dir": data_dir}}
    for state in get_graph().stream(state, config, stream_mode="values"):
        for entry in state.get("trace", [])[seen:]:
            on_step and on_step(entry)
        seen = len(state.get("trace", []))
    return RunResult(
        run_id=uuid.uuid4().hex[:12], request=request, final=state["final"], raw_proposal=state["proposal"],
        overrides=state["overrides"], plan=state.get("router", {}).get("plan", []), trace=state["trace"],
        returned_rules=state.get("returned_rules", {}), stamp=build_stamp(meter.served, data_dir),
        model_calls=meter.calls, tokens={"input": meter.input_tokens, "output": meter.output_tokens},
        seconds=round(time.time() - start, 1), error=state.get("error", ""))
