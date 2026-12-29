"""Read-only data the tools and the guards share."""
import csv
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from desk.settings import ROOT, get_settings

LEVELS = ["none", "read", "write", "admin"]


@dataclass(frozen=True)
class World:
    """The directory, the entitlement matrix, the tickets, the access history and the policy folder."""
    employees: dict[str, dict]
    matrix: dict[tuple[str, str], dict]      # (role, system) -> row
    tickets: dict[str, dict]
    history: list[dict]
    policy_dir: Path


def _rows(folder: Path, name: str) -> list[dict]:
    path = folder / name
    if not path.exists():
        raise SystemExit(f"Data file missing: {path.name} (unzip the Data folder into data/)")
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@lru_cache
def load_world(data_dir: str | None = None) -> World:
    """Load the data folder once. data_dir defaults to the one named in settings."""
    folder = Path(data_dir) if data_dir else ROOT / get_settings().data_dir
    return World(
        employees={r["employee_id"]: r for r in _rows(folder, "employees.csv")},
        matrix={(r["role"], r["system"]): r for r in _rows(folder, "entitlements_matrix.csv")},
        tickets={r["ticket_id"]: r for r in _rows(folder, "tickets.csv")},
        history=_rows(folder, "access_history.csv"),
        policy_dir=folder / "policy",
    )


def days_between(start: str, end: str | None = None) -> int:
    """Whole days from start to end (default: the desk's today). Dates are computed here, not by the model."""
    end = end or get_settings().today
    return (date.fromisoformat(end) - date.fromisoformat(start)).days
