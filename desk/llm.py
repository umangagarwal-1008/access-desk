"""The only place a model is created. Tests and a later session swap this one function."""
from functools import lru_cache

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from desk.settings import get_settings, require_env


@lru_cache
def make_llm() -> ChatOpenAI:
    """The chat model, from settings and the two environment variables."""
    s, env = get_settings(), require_env("OPENAI_API_KEY", "OPENAI_BASE_URL")
    # use_responses_api=False: LangChain otherwise sends 6-series tool calls to the Responses API, which takes no seed
    return ChatOpenAI(model=s.model, use_responses_api=False, reasoning_effort=s.reasoning_effort, temperature=s.temperature, seed=s.seed, max_retries=s.max_retries, timeout=s.timeout_seconds,
                      api_key=env["OPENAI_API_KEY"], base_url=env["OPENAI_BASE_URL"])


@lru_cache
def make_embeddings() -> OpenAIEmbeddings:
    """The embedding model, through the same base URL."""
    s, env = get_settings(), require_env("OPENAI_API_KEY", "OPENAI_BASE_URL")
    return OpenAIEmbeddings(model=s.embedding_model, api_key=env["OPENAI_API_KEY"], base_url=env["OPENAI_BASE_URL"],
                            check_embedding_ctx_length=False, timeout=s.timeout_seconds, max_retries=s.max_retries)
