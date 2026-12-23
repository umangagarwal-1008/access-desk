"""The three read-only lookups the risk agent can call, and the approver lookup the guards use."""
from desk.tools import World, days_between


def employee_directory(world: World, employee_id: str, system: str) -> dict:
    """Facts about one employee and what their role allows on one system. Dates are computed in code."""
    person = world.employees.get(employee_id)
    if person is None:
        return {"error": f"No employee {employee_id}"}
    entry = world.matrix.get((person["role"], system))
    out = {
        "employee_id": employee_id, "team": person["team"], "role": person["role"],
        "contractor": person["contractor"] == "1", "contract_end_date": person["contract_end_date"] or None,
        "days_since_start": days_between(person["start_date"]),
        "role_max_level_on_system": entry["max_level"] if entry else "none",
        "system_data_sensitive": entry["data_sensitive"] == "1" if entry else None,
        "system_production": entry["production"] == "1" if entry else None,
    }
    if person["team_change_date"]:
        out.update(previous_team=person["previous_team"], previous_role=person["previous_role"],
                   previous_manager_id=person["previous_manager_id"], team_change_date=person["team_change_date"],
                   days_since_team_change=days_between(person["team_change_date"]))
    return out


def ticket_lookup(world: World, ticket_id: str) -> dict:
    """One ticket with its status, type, opener and age in days. The summary is for the agent to read."""
    t = world.tickets.get(ticket_id)
    if t is None:
        return {"error": f"No ticket {ticket_id}"}
    return {"ticket_id": ticket_id, "summary": t["summary"], "status": t["status"],
            "is_open": t["status"] in ("open", "in_progress"), "ticket_type": t["ticket_type"],
            "opened_by": t["opened_by"], "age_days": days_between(t["opened_date"])}


def access_history(world: World, employee_id: str) -> dict:
    """Past grants, denials and removals for one employee, oldest first."""
    rows = [{k: r[k] for k in ("system", "level", "event", "event_date", "expires_date", "note")}
            for r in world.history if r["employee_id"] == employee_id]
    return {"employee_id": employee_id, "events": sorted(rows, key=lambda r: r["event_date"])}


def approver_role(world: World, system: str) -> str | None:
    """The approver role for a system, from the matrix. Used by the guards, never left to the model."""
    return next((row["approver_role"] for (_, name), row in world.matrix.items() if name == system), None)
