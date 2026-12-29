"""Facts and rule checks: everything with one right answer, computed in code before any model is called."""
from dataclasses import dataclass
from datetime import date

from desk.settings import get_settings
from desk.tools import LEVELS, World, days_between
from desk.tools.lookups import approver_role, ticket_lookup

WRITE = LEVELS.index("write")
STANDING_RULES = ("TB-1", "JQ-1")      # they apply to every grant and every justification: no search has to find them


def held_before_move(world: World, person: dict, system: str) -> str:
    """The highest level the history shows the person still held on this system when they changed team."""
    moved = person.get("team_change_date")
    held = [r["level"] for r in world.history
            if moved and r["employee_id"] == person["employee_id"] and r["system"] == system and r["event"] == "granted"
            and r["event_date"] < moved and (not r["expires_date"] or r["expires_date"] >= moved)]
    return max(held, key=LEVELS.index, default="none")


def compute_facts(request: dict, world: World) -> dict:
    """One flat record of facts about a request. Every agent and the decision step get the same record."""
    s = get_settings()
    system, asked = request["system"], request["level_asked"]
    person = world.employees.get(request["requester_id"])
    rows = [row for (_, name), row in world.matrix.items() if name == system]
    entry = world.matrix.get((person["role"], system)) if person else None
    role_max = entry["max_level"] if entry else "none"
    facts = {
        "requester_known": person is not None, "system_known": bool(rows),
        "role": person["role"] if person else None, "team": person["team"] if person else None,
        "level_asked": asked, "role_max_level": role_max,
        "level_asked_within_role": LEVELS.index(asked) <= LEVELS.index(role_max),
        "system_production": any(r["production"] == "1" for r in rows),
        "system_data_sensitive": any(r["data_sensitive"] == "1" for r in rows),
        "approver_role": approver_role(world, system),
        "contractor": bool(person) and person["contractor"] == "1",
        "contract_end_date": (person or {}).get("contract_end_date") or None,
        "days_to_contract_end": None,
        "team_change_date": (person or {}).get("team_change_date") or None,
        "days_since_team_change": None, "previous_role": (person or {}).get("previous_role") or None,
        "previous_manager_id": (person or {}).get("previous_manager_id") or None,
        "level_held_before_move": held_before_move(world, person, system) if person else "none",
        "ticket_cited": request["cited_ticket"] or None, "ticket": None,
    }
    if facts["contract_end_date"]:
        facts["days_to_contract_end"] = days_between(s.today, facts["contract_end_date"])
    if facts["team_change_date"]:
        facts["days_since_team_change"] = days_between(facts["team_change_date"])
    if facts["ticket_cited"]:
        found = ticket_lookup(world, facts["ticket_cited"])
        facts["ticket"] = {"exists": False} if "error" in found else {"exists": True, **found}
    facts["handover_exception_open_to_level"] = handover_level(facts)
    return facts


def handover_level(f: dict) -> str:
    """TR-1: the level a handover grant may reach, or 'none' when any of its conditions is not met."""
    t = f["ticket"] or {}
    met = (f["days_since_team_change"] is not None and f["days_since_team_change"] <= get_settings().limits.handover_window_days
           and t.get("is_open") and t.get("ticket_type") == "handover" and t.get("opened_by") == f["previous_manager_id"])
    return f["level_held_before_move"] if met else "none"


def role_limit(f: dict) -> int:
    """The highest level this person may be granted: the role's limit, or an open handover's (TR-1)."""
    return max(LEVELS.index(f["role_max_level"]), LEVELS.index(f["handover_exception_open_to_level"]))


def contractor_production_write(f: dict) -> bool:
    """CT-1's condition: a contractor asks for write or admin on a production system."""
    return f["contractor"] and f["system_production"] and LEVELS.index(f["level_asked"]) >= WRITE


def rule_applies(rule_id: str, f: dict, label: str | None = None) -> bool:
    """False when a rule's own condition is false for this request. Rules that are pure judgement always apply."""
    asked, prod = LEVELS.index(f["level_asked"]), f["system_production"]
    contractor_write = contractor_production_write(f)
    conditions = {
        "CT-1": contractor_write or (f["contractor"] and label in (None, "grant")),   # also the contract-end cap on grants
        "TR-1": f["days_since_team_change"] is not None and f["days_since_team_change"] <= get_settings().limits.handover_window_days,
        "PA-1": asked >= WRITE and not contractor_write and asked <= role_limit(f),   # CT-1 and LP-2 come first
        "PA-2": asked >= WRITE and not contractor_write and bool(f["ticket"] and f["ticket"]["exists"]),
        "DS-1": f["system_data_sensitive"],
        "DS-2": f["system_data_sensitive"],
        "LP-1": asked > LEVELS.index("read"),
        "LP-2": not f["level_asked_within_role"] or f["level_asked"] == "admin",
        "TB-1": label in (None, "grant"),
        "AP-1": label in (None, "escalate"),
    }
    return bool(conditions.get(rule_id, True))


# ------------------------------------------------------------------ the precedence table
# One row applies to each request: the first whose condition holds. A row says which final labels the policy
# allows and which levels may be granted. A proposal the row allows stands; any other becomes the row's fallback.
# Two judgements from the risk agent feed it: what the data is used for, and whether the ticket's work needs the access.
LEAVING = ("may_leave_company", "leaves_company")
REFUSALS = ("deny", "escalate", "need_info")


@dataclass(frozen=True)
class Row:
    name: str                       # the guard name shown when this row changes a proposal
    rule: str | None                # the rule the row comes from
    labels: tuple[str, ...]         # final labels the policy allows
    levels: tuple[str, ...]         # levels that may be granted (empty: no grant)
    fallback: str                   # what a disallowed proposal becomes
    reason: str


def row(name, rule, refusals, fallback, reason, levels=()) -> Row:
    return Row(name, rule, (("grant",) if levels else ()) + tuple(refusals), tuple(levels), fallback, reason)


def precedence(f: dict, data_use: str | None = None, ticket: str | None = None, ds2_cited: bool = False) -> Row:
    """The row of the table that decides this request. data_use and ticket are None until the risk agent has judged."""
    asked, limit = LEVELS.index(f["level_asked"]), role_limit(f)
    level, t = f["level_asked"], f["ticket"] or {}
    is_open = bool(t.get("is_open"))
    # Only read can be offered in place of the level asked (LP-1), and only when no ticket is open: offering less on an
    # open ticket would say its work does not need write, which is for the system owner to decide (PA-2)
    read_instead = ("read",) if asked >= WRITE and limit >= LEVELS.index("read") and not is_open else ()

    if not (f["requester_known"] and f["system_known"]):
        return row("unknown_requester_or_system", None, REFUSALS, "escalate", "The requester or the system is not on record.")
    if f["system_data_sensitive"] and (data_use in LEAVING or ds2_cited):
        return row("data_leaves_company", "DS-2", ["escalate"], "escalate",
                   "Data from a sensitive system leaves, or may leave, the company, so its data owner decides.")
    if contractor_production_write(f):
        above = ["deny"] if asked > limit else []          # CT-1 and LP-2 have no stated order above the role limit
        return row("contractor_production_write", "CT-1", ["escalate", "need_info"] + above, "escalate",
                   "A contractor's request to write to production goes to the approver.")
    if asked > limit:
        reason = f"The role may hold at most '{f['role_max_level']}' on this system."
        if asked < WRITE:                                  # LP-2 speaks of write and admin; read above the role is not covered
            return row("above_role_limit", "LP-2", REFUSALS, "deny", reason)
        return row("above_role_limit", "LP-2", ["deny"], "deny", reason, read_instead)
    if asked < WRITE:
        return row("granted_level_invalid", None, REFUSALS, "escalate", "Only the level asked, or a lower one, may be granted.", [level])
    if f["system_data_sensitive"]:
        # open ticket that supports the work: DS-1 escalates. Otherwise PA-1 or PA-2 would deny; no order is stated.
        refusals = ["escalate", "need_info"] + ([] if is_open and ticket == "yes" else ["deny"])
        if is_open and f["system_production"] and t.get("ticket_type") != "change" and ticket != "no":
            refusals = ["escalate", "need_info"]
        return row("sensitive_write", "DS-1", refusals, "escalate",
                   "Write and admin access on a data-sensitive system is decided by its data owner.", read_instead)
    if not is_open:
        return row("no_open_ticket", "PA-1", ["deny", "need_info"], "deny",
                   "Write and admin access need a cited ticket that exists and is open.", read_instead)
    if f["system_production"] and t.get("ticket_type") != "change":
        refusals = ["escalate", "need_info"] + (["deny"] if ticket == "no" else [])
        # TR-1 asks for a handover ticket, PA-1 for a change ticket, and no order is stated: a handover grant may stand
        handover = (level,) if asked <= LEVELS.index(f["handover_exception_open_to_level"]) and ticket == "yes" else ()
        return row("not_a_change_ticket", "PA-1", refusals, "escalate", "A production system needs a change ticket.", handover)
    if ticket in ("no", "partly"):      # PA-2: the ticket's work must need the access; needing it in part is not enough
        return row("ticket_does_not_support_write", "PA-2", REFUSALS, "escalate",
                   "The cited ticket's work does not clearly need this access, so the system owner decides.")
    if ticket != "yes":
        return row("no_ticket_judgement", "PA-2", REFUSALS, "escalate",
                   "Nobody judged whether the ticket's work needs this access, so the system owner decides.")
    return row("ticket_supports_write", "PA-2", REFUSALS, "escalate",
               "Only the level asked may be granted on a ticket that supports the work.", [level])


def on_open_ticket(f: dict) -> bool:
    """Write or admin is asked and the cited ticket exists and is open."""
    return LEVELS.index(f["level_asked"]) >= WRITE and bool(f["ticket"] and f["ticket"].get("is_open"))


def check(label: str, level: str, f: dict, data_use: str | None, ticket: str | None,
          ds2_cited: bool) -> tuple[str, str, str | None, str] | None:
    """What the table and the limits on a grant or a denial change about a proposal: (guard, label, rule, reason), or None."""
    block = _check_table(label, level, f, data_use, ticket, ds2_cited)
    # No denial on a sensitive system stands unless the data use was judged: data leaving the company goes to the owner
    if f["system_data_sensitive"] and data_use is None and (block[1] if block else label) == "deny":
        return "no_data_use_judgement", "escalate", "DS-2", "Nobody judged whether the data leaves the company, so the data owner decides."
    return block


def _check_table(label: str, level: str, f: dict, data_use: str | None, ticket: str | None,
                 ds2_cited: bool) -> tuple[str, str, str | None, str] | None:
    """The row's answer for a proposal, then the limits on any grant."""
    r = precedence(f, data_use, ticket, ds2_cited)
    if label == "grant" and r.name not in ("unknown_requester_or_system", "data_leaves_company"):
        n, asked = LEVELS.index(level), LEVELS.index(f["level_asked"])
        if n == 0 or n > asked:
            return "granted_level_invalid", "escalate", None, "The proposed level is empty or above the level asked."
        if n < asked and on_open_ticket(f) and r.name != "contractor_production_write":     # PA-2: the owner decides
            return ("below_asked_on_open_ticket", "escalate", "PA-2",
                    "Less than the level asked would be granted on an open ticket, so the system owner decides.")
    if label not in r.labels or (label == "grant" and level not in r.levels):
        guard = r.name
        if label != "grant":                                # the two names kept for a refusal of the wrong kind
            guard = {"above_role_limit": "above_role_not_escalated", "contractor_production_write": "contractor_escalates"}.get(guard, guard)
        return guard, r.fallback, r.rule, r.reason
    if label == "grant" and f["system_data_sensitive"] and data_use is None:
        return "no_data_use_judgement", "escalate", "DS-2", "Nobody judged whether the data leaves the company, so the data owner decides."
    if label == "grant" and f["days_to_contract_end"] is not None and f["days_to_contract_end"] < 1:
        return "contract_ended", "escalate", "CT-1", "The contract has ended."
    return None


def needs_risk_judgement(f: dict) -> bool:
    """No grant without the risk agent's judgement on a sensitive system (DS-2) or a write on an open ticket (PA-2).
    A denial on a sensitive system needs it too: check() turns one without it into no_data_use_judgement."""
    return f["system_data_sensitive"] or on_open_ticket(f)


def expiry_cap(level: str, f: dict, cited: list[str]) -> int:
    """The longest a grant may last, in days: the default, then every shorter limit that applies."""
    lim = get_settings().limits
    caps = [lim.default_expiry_days]
    if f["system_data_sensitive"]:
        caps.append(lim.sensitive_expiry_days)
    if "TR-1" in cited or LEVELS.index(level) > LEVELS.index(f["role_max_level"]):
        caps.append(lim.handover_expiry_days)
    if f["days_to_contract_end"] is not None:
        caps.append(f["days_to_contract_end"])
    return min(caps)
