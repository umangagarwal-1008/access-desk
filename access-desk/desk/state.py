"""The state that flows through the graph."""
import operator
from typing import Annotated, Any, TypedDict


class DeskState(TypedDict, total=False):
    request: dict                                   # the request row, as the requester wrote it
    router: dict                                    # the router's choice: specialists, need_info, question
    done: Annotated[list[str], operator.add]        # specialists that have run
    policy: dict                                    # policy agent's finding
    risk: dict                                      # risk agent's finding
    trace: Annotated[list[dict], operator.add]      # one entry per step, for the app and the scoring
    returned_rules: dict[str, str]                  # rule ID -> text, for every rule a search returned
    error: str                                      # set when a step failed; the decision becomes escalate
    proposal: dict                                  # the decision step's raw proposal
    final: dict                                     # the label after the guards
    overrides: list[str]                            # guard overrides, by name
