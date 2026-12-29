"""The bounded tool loop and the request text that the specialists share."""
import json

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from pydantic import ValidationError

from desk.llm import make_llm


def request_text(state: dict) -> str:
    """The request as the requester wrote it, the facts, and the findings of specialists that already ran."""
    r = state["request"]
    text = (f"Request {r['request_id']}, submitted {r['submitted_date']}\nRequester: {r['requester_id']}\n"
            f"System: {r['system']}\nLevel asked: {r['level_asked']}\nCited ticket: {r['cited_ticket'] or 'none'}\n"
            f"Justification: {r['justification']}")
    if state.get("facts"):
        text += f"\n\nFacts from the company's records, computed in code:\n{json.dumps(state['facts'], indent=1)}"
    for name in ("risk", "policy"):
        if state.get(name):
            text += f"\n\nFindings of the {name} specialist:\n{json.dumps(state[name]['finding'], indent=1)}"
    return text


def run_tool_loop(system: str, user: str, tools: list, cap: int, fail_step: bool = False) -> tuple[list, list[dict]]:
    """Let the model call tools until it stops or the cap is reached. Returns the messages and the calls made.
    Bad arguments are reported to the model. With fail_step, a tool that fails for any other reason fails the step."""
    llm, by_name = make_llm().bind_tools(tools), {t.name: t for t in tools}
    messages, calls = [SystemMessage(system), HumanMessage(user)], []
    for _ in range(cap + 1):                          # at most cap calls, plus one reply that ends the loop
        reply = llm.invoke(messages)
        messages.append(reply)
        if not reply.tool_calls:
            break
        for call in reply.tool_calls:
            if len(calls) >= cap or call["name"] not in by_name:
                out = {"error": "Tool not available or call limit reached. Give your finding now."}
            else:
                try:
                    out = by_name[call["name"]].invoke(call["args"])
                except Exception as exc:              # a bad argument is reported to the model, not raised
                    if fail_step and not isinstance(exc, ValidationError):
                        raise
                    out = {"error": f"{type(exc).__name__}: invalid arguments"}
                calls.append({"tool": call["name"], "args": call["args"], "result": out})
            messages.append(ToolMessage(json.dumps(out), tool_call_id=call["id"]))
    return messages, calls


def finish(messages: list, schema, instruction: str = "Now give your finding."):
    """One structured-output call that turns the conversation so far into the agent's finding."""
    return make_llm().with_structured_output(schema).invoke(messages + [HumanMessage(instruction)])
