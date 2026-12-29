"""Read-only lookups: tickets and access history for the facts step and the risk agent, and the approver role."""
from desk.tools import World, days_between


def ticket_lookup(world: World, ticket_id: str) -> dict:
    """One ticket with its status, type, opener and age in days. The summary is for the agent to read."""
    t = world.tickets.get(ticket_id)
    if t is None:
        return {"error": f"No ticket {ticket_id}"}
    return {"ticket_id": ticket_id, "summary": t["summary"], "status": t["status"],
            "is_open": t["status"] in ("open", "in_progress"), "ticket_type": t["ticket_type"],
            "opened_by": t["opened_by"], "age_days": days_between(t["opened_date"])}


def requester_tickets(world: World, employee_id: str, cited: str) -> dict:
    """Every ticket this person opened, apart from the one the request cites."""
    ids = sorted(i for i, t in world.tickets.items() if t["opened_by"] == employee_id and i != cited)
    return {"employee_id": employee_id, "tickets": [ticket_lookup(world, i) for i in ids]}


def access_history(world: World, employee_id: str) -> dict:
    """Past grants, denials and removals for one employee, oldest first."""
    rows = [{k: r[k] for k in ("system", "level", "event", "event_date", "expires_date", "note")}
            for r in world.history if r["employee_id"] == employee_id]
    return {"employee_id": employee_id, "events": sorted(rows, key=lambda r: r["event_date"])}


def approver_role(world: World, system: str) -> str | None:
    """The approver role for a system, from the matrix. Used by the guards, never left to the model."""
    return next((row["approver_role"] for (_, name), row in world.matrix.items() if name == system), None)
