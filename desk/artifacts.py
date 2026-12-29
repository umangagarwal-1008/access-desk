"""Run artifacts: runs/<run_id>/ with input.json, output.json, trace.json and, when scored, scores.json."""
import json
import os
from pathlib import Path

from desk.settings import ROOT, get_settings


def run_dir(run_id: str) -> Path:
    """The folder for one run. DESK_RUNS_DIR, when set, replaces the folder named in settings."""
    return Path(os.environ.get("DESK_RUNS_DIR") or ROOT / get_settings().runs_dir) / run_id


def write_artifacts(run_id: str, **files) -> None:
    """Write each keyword argument as <name>.json. A failure to write is reported and never changes a decision."""
    try:
        folder = run_dir(run_id)
        folder.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            (folder / f"{name}.json").write_text(json.dumps(content, indent=2, default=str))
    except (OSError, TypeError, ValueError) as exc:
        print(f"Run artifacts not written for {run_id}: {type(exc).__name__}")
