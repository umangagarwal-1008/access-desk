"""Settings: one YAML file for everything that is not secret, and a check for the two secrets."""
import hashlib
import os
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = ROOT / "config" / "settings.yaml"


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_hops: int
    max_searches: int
    max_tool_calls: int
    top_k: int
    rrf_k: int
    default_expiry_days: int
    sensitive_expiry_days: int
    handover_expiry_days: int
    handover_window_days: int


class Settings(BaseModel):
    """Every key in settings.yaml. An unknown or missing key stops the start-up."""
    model_config = ConfigDict(extra="forbid")
    model: str
    judge_model: str
    embedding_model: str
    reasoning_effort: str
    temperature: float
    seed: int
    timeout_seconds: int
    max_retries: int
    today: str
    data_dir: str
    runs_dir: str
    limits: Limits
    thresholds: dict[str, float]
    prompts: dict[str, str]


@lru_cache
def get_settings() -> Settings:
    """Read and validate config/settings.yaml once."""
    return Settings(**yaml.safe_load(CONFIG_FILE.read_text()))


def config_hash() -> str:
    """Short hash of the settings file, so a result says which configuration produced it."""
    return hashlib.sha256(CONFIG_FILE.read_bytes()).hexdigest()[:8]


def require_env(*names: str) -> dict[str, str]:
    """Return the named environment variables; stop with a one-line message naming a missing one."""
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        raise SystemExit(f"Missing environment variable: {', '.join(missing)} (see .env.example)")
    return {n: os.environ[n] for n in names}
