from __future__ import annotations

import os
from functools import lru_cache

import httpx
from openai import AsyncOpenAI
from pydantic_settings import BaseSettings


class LLMConfig(BaseSettings):
    openai_api_key: str = ""
    openai_api_base: str = ""
    openai_model_primary: str = "gpt-4o"
    openai_model_fallback: str = "gpt-3.5-turbo"
    openai_temperature_decision: float = 0.2
    openai_temperature_conversation: float = 0.7
    ssl_verify: str = "true"

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache
def get_llm_config() -> LLMConfig:
    return LLMConfig()


def get_llm_client() -> AsyncOpenAI:
    config = get_llm_config()

    verify_ssl = config.ssl_verify.lower() not in ("false", "0", "no")
    http_client = httpx.AsyncClient(verify=verify_ssl)

    base_url = config.openai_api_base or None
    api_key = config.openai_api_key

    # If the key starts with "Basic " it is meant for HTTP Basic auth,
    # not the OpenAI SDK's default Bearer scheme.  Pass it via a custom
    # Authorization header so it is sent verbatim.
    default_headers: dict[str, str] = {}
    if api_key.startswith("Basic "):
        default_headers["Authorization"] = api_key
        api_key = "unused"  # SDK requires a non-empty api_key

    return AsyncOpenAI(
        api_key=api_key,
        base_url=base_url,
        default_headers=default_headers or None,
        http_client=http_client,
    )


def load_prompt(template_name: str) -> str:
    prompts_dir = os.path.join(os.path.dirname(__file__), "..", "..", "prompts")
    path = os.path.join(prompts_dir, f"{template_name}.md")
    with open(path, "r") as f:
        return f.read()
