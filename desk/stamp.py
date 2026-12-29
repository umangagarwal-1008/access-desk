"""The run stamp: which version of everything produced a result."""
import hashlib
import os
from pathlib import Path

from desk.prompts import load_prompt
from desk.settings import ROOT, config_hash, get_settings
from desk.tools import load_world
from desk.tools.policy_search import policy_version


def tree_hash(folder: Path, pattern: str) -> str:
    """Short hash of every matching file under a folder, the same on every platform: the files in the order of their
    relative paths, with LF line endings."""
    digest = hashlib.sha256()
    for name, path in sorted((p.relative_to(folder).as_posix(), p) for p in folder.rglob(pattern)):
        digest.update(name.encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()[:8]


def build_stamp(served_models: list[str], data_dir: str | None = None) -> dict:
    """App version (dev outside a container), prompt versions and hashes, policy, code, model, config, environment."""
    s = get_settings()
    return {
        "app_version": os.environ.get("APP_VERSION", "dev"),
        "prompts": {n: f"{load_prompt(n).version}#{load_prompt(n).hash}" for n in s.prompts},
        "policy_version": policy_version(load_world(data_dir)),
        "policy_hash": tree_hash(load_world(data_dir).policy_dir, "*.md"),
        "code_hash": tree_hash(ROOT / "desk", "*.py"),
        "model_requested": s.model,
        "model_served": sorted(set(served_models)),
        "reasoning_effort": s.reasoning_effort,
        "config_hash": config_hash(),
        "app_env": os.environ.get("APP_ENV", "dev"),
    }
