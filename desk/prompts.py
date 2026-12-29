"""Prompt loader: each prompt is a YAML file with an id, a version and a template."""
import hashlib
from dataclasses import dataclass
from functools import lru_cache

import yaml

from desk.settings import ROOT, get_settings


@dataclass(frozen=True)
class Prompt:
    id: str
    version: str
    template: str

    @property
    def hash(self) -> str:
        """Short hash of the template text: an edit without a version bump changes this."""
        return hashlib.sha256(self.template.encode()).hexdigest()[:8]

    def render(self, **values) -> str:
        """Fill the named placeholders; the templates contain no other braces."""
        return self.template.format_map(values)


@lru_cache
def load_prompt(name: str) -> Prompt:
    """Load prompts/<name>.yaml and refuse to start if its version is not the one settings expect."""
    data = yaml.safe_load((ROOT / "prompts" / f"{name}.yaml").read_text())
    expected = get_settings().prompts[name]
    if str(data["version"]) != expected:
        raise SystemExit(f"Prompt {name} is version {data['version']}, settings expect {expected}")
    return Prompt(data["id"], str(data["version"]), data["template"])
