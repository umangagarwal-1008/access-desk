"""The run stamp: which version of everything produced a result."""
import os

from desk.prompts import load_prompt
from desk.settings import config_hash, get_settings
from desk.tools import load_world
from desk.tools.policy_search import policy_version


def build_stamp(served_models: list[str], data_dir: str | None = None) -> dict:
    """App version (dev outside a container), prompt versions and hashes, policy, model, config, environment."""
    s = get_settings()
    return {
        "app_version": os.environ.get("APP_VERSION", "dev"),
        "prompts": {n: f"{load_prompt(n).version}#{load_prompt(n).hash}" for n in s.prompts},
        "policy_version": policy_version(load_world(data_dir)),
        "model_requested": s.model,
        "model_served": sorted(set(served_models)),
        "config_hash": config_hash(),
        "app_env": os.environ.get("APP_ENV", "dev"),
    }
