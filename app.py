"""The access desk as a web page: fill in a request, watch the steps, read the decision, score it."""
from pathlib import Path

import pandas as pd
import streamlit as st

from desk.service import run_case
from desk.settings import require_env
from desk.tools.policy_search import get_index
from evals.score import load_case, score_run

CASE = load_case(Path(__file__).parent / "evals" / "cases" / "case_001.json")
FIELDS = ["requester_id", "system", "level_asked", "cited_ticket", "justification"]

st.set_page_config(page_title="Access desk", layout="wide")
st.title("Access desk")

try:                                        # a missing variable gives one line naming it, never a value
    require_env("OPENAI_API_KEY", "OPENAI_BASE_URL")
except SystemExit as exc:
    st.error(str(exc))
    st.stop()

try:
    with st.spinner("Building the policy index (once per start)..."):
        get_index(None)
except SystemExit as exc:
    st.error(str(exc))
    st.stop()


def load_sample() -> None:
    """Fill the form from the sample case and forget any earlier result."""
    st.session_state.update({k: CASE["input"][k] for k in FIELDS}, result=None, score=None)


if "justification" not in st.session_state:
    load_sample()
st.button("Load sample case", on_click=load_sample)

c1, c2, c3 = st.columns(3)
c1.text_input("Requester", key="requester_id")
c2.text_input("System", key="system")
c3.selectbox("Level asked", ["read", "write", "admin"], key="level_asked")
st.text_input("Cited ticket (optional)", key="cited_ticket")
st.text_area("Justification", key="justification", height=120)

if st.button("Run", type="primary"):
    request = {**CASE["input"], **{k: st.session_state[k] for k in FIELDS}}
    with st.status("Running the desk...", expanded=True) as status:
        st.session_state.result = run_case(request, on_step=lambda e: st.write(f"Step done: {e['step']}"))
        status.update(label="Done", state="complete")
    st.session_state.score = None

result = st.session_state.get("result")
if result:
    final, raw = result.final, result.raw_proposal
    st.subheader(f"Decision: {final['label']}")
    left, right = st.columns(2)
    left.write(f"Granted level: {final['granted_level']}  \nExpiry: {final['expiry_date']}  \n"
               f"Escalate to: {final['escalate_to']}  \nCited rules: {', '.join(final['reason_codes']) or 'none'}")
    left.write(final["rationale"])
    sent_to = next((t["sent_to"] for t in result.trace if "sent_to" in t), [])
    if sent_to:                                   # the model proposed twice: show what it said first and why it was asked again
        right.write(f"Model's first proposal: **{result.first_proposal['label']}**  \n"
                    f"Code sent it back and asked for the {' and '.join(sent_to)} specialist{'s' if len(sent_to) > 1 else ''} before a second proposal.")
    right.write(f"Model's {'second' if sent_to else 'raw'} proposal: **{raw['label']}** (final: **{final['label']}**)  \n"
                f"Guards that changed it: {', '.join(result.overrides) or 'none'}")
    right.write(f"{result.model_calls} model calls, {result.seconds} s, run {result.run_id}")
    with st.expander("Run stamp"):
        st.json(result.stamp)

    same_as_sample = result.request == CASE["input"]
    if st.button("Score this run", disabled=not same_as_sample):
        with st.spinner("Scoring (two judged scores)..."):
            st.session_state.score = score_run(CASE, result)
    if not same_as_sample:
        st.caption("Scoring compares with the sample case's expected decision, so it needs the unedited sample.")

row = st.session_state.get("score")
if row:
    passfail = lambda group: [{"check": k, "result": "pass" if v else "fail"} for k, v in group.items()]
    judged = [{"check": k, "result": f"{v['score']:.2f} ({'pass' if v['passed'] else 'fail'})"} for k, v in row["judged"].items()]
    st.subheader("Criteria checks")
    st.table(pd.DataFrame(passfail(row["criteria_checks"]) + judged))
    st.subheader("Diagnostics (information only)")
    info = [{"check": k, "result": ("yes" if v else "no (information: the desk may cite a different applicable rule)") if k == "cited_every_rule_in_answer_key" else ("pass" if v else "fail")}
            for k, v in row["diagnostics"].items()]
    st.table(pd.DataFrame(info))
