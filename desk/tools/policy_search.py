"""Lookup 4: hybrid search over the policy documents (BM25 plus embeddings, fused by reciprocal rank)."""
import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from rank_bm25 import BM25Okapi

from desk.llm import make_embeddings
from desk.settings import get_settings
from desk.tools import World, load_world

RULE_ID = re.compile(r"^\*\*([A-Z]{2}-\d+)")
tokens = lambda text: re.findall(r"[a-z0-9_]+", text.lower())


@dataclass(frozen=True)
class Chunk:
    rule_id: str | None     # the rule this paragraph belongs to, taken from the bold ID that opens it
    source: str             # the policy file
    text: str


def chunk_policy(world: World) -> list[Chunk]:
    """One chunk per paragraph, after each file's title and version line."""
    chunks = []
    for path in sorted(world.policy_dir.glob("*.md")):
        rule = None
        for para in path.read_text().split("\n\n")[1:]:
            rule = (RULE_ID.match(para) or [None, rule])[1]
            if "not covered by this policy" in para:          # a note on the policy's scope, not part of the rule above it
                rule = None
            if para.strip():
                chunks.append(Chunk(rule, path.name, para.strip()))
    return chunks


def rule_text(world: World, rule_id: str) -> str:
    """Every paragraph of one rule, as written."""
    return "\n".join(c.text for c in chunk_policy(world) if c.rule_id == rule_id)


def policy_version(world: World) -> str:
    """The version printed on the policy files; they must agree."""
    versions = {m for p in world.policy_dir.glob("*.md") for m in re.findall(r"Policy version ([\d.]+)", p.read_text())}
    return ",".join(sorted(versions))


class PolicyIndex:
    """BM25 and embedding rankings over the chunks, fused with reciprocal rank fusion."""

    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        self.bm25 = BM25Okapi([tokens(c.text) for c in chunks])
        self.vectors = np.array(make_embeddings().embed_documents([c.text for c in chunks]))   # one call

    def search(self, query: str) -> list[Chunk]:
        """The top chunks for one query."""
        limits = get_settings().limits
        lexical = np.argsort(-self.bm25.get_scores(tokens(query)))
        vector = np.array(make_embeddings().embed_query(query))
        semantic = np.argsort(-(self.vectors @ vector))
        score = {i: 0.0 for i in range(len(self.chunks))}
        for ranking in (lexical, semantic):
            for rank, i in enumerate(ranking):
                score[i] += 1 / (limits.rrf_k + rank + 1)
        best = sorted(score, key=score.get, reverse=True)[: limits.top_k]
        return [self.chunks[i] for i in best]


@lru_cache
def get_index(data_dir: str | None = None) -> PolicyIndex:
    """Built the first time it is needed, then cached for the life of the process. A failed build stops with one line."""
    try:
        return PolicyIndex(chunk_policy(load_world(data_dir)))
    except Exception as exc:
        raise SystemExit(f"The policy index could not be built ({type(exc).__name__}): the embeddings endpoint did not answer in time or refused the call.") from None


def search_policy(index: PolicyIndex, query: str) -> dict:
    """Run one search and return the chunks with their rule IDs."""
    return {"query": query, "chunks": [{"rule_id": c.rule_id, "text": c.text} for c in index.search(query)]}
