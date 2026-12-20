"""A small OpenAI-compatible chat client for the prompt builder.

LM Studio, Ollama (``/v1``), vLLM and cloud endpoints all speak
``POST {base}/chat/completions``. Configuration, first match wins:

1. the request (the webapp sends its Settings -> LLM choice),
2. ``BLENDER_MCP_LLM_URL`` / ``BLENDER_MCP_LLM_MODEL`` / ``BLENDER_MCP_LLM_KEY``
   (``OPENAI_API_BASE`` / ``OPENAI_API_KEY`` also count),
3. discovery: the model loaded in LM Studio, else the first Ollama model.

Discovery uses 127.0.0.1, not localhost: on Windows localhost can resolve to ::1,
where another program (WSL's relay, for one) may answer on the same port.
"""

from __future__ import annotations

import base64
import logging
import os
from dataclasses import dataclass
from typing import Any

import httpx

from blender_mcp.projects.depot import DepotError

logger = logging.getLogger(__name__)

LMSTUDIO = "http://127.0.0.1:1234"
OLLAMA = "http://127.0.0.1:11434"


@dataclass
class LLMConfig:
    base_url: str  # ends in /v1
    model: str
    api_key: str = ""
    source: str = ""  # request, env, lmstudio, ollama
    vision: bool = False

    def public(self) -> dict[str, Any]:
        return {"base_url": self.base_url, "model": self.model, "source": self.source, "vision": self.vision}


def _v1(url: str) -> str:
    url = url.rstrip("/")
    return url if url.endswith("/v1") else url + "/v1"


async def _lmstudio_models(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    r = await client.get(f"{LMSTUDIO}/api/v0/models", timeout=2.0)
    r.raise_for_status()
    return [m for m in r.json().get("data", []) if m.get("type") in ("llm", "vlm")]


async def _ollama_models(client: httpx.AsyncClient) -> list[str]:
    r = await client.get(f"{OLLAMA}/api/tags", timeout=2.0)
    r.raise_for_status()
    return [m["name"] for m in r.json().get("models", []) if "embed" not in m["name"]]


async def available() -> dict[str, Any]:
    """Models the webapp can offer: LM Studio (loaded ones first) and Ollama."""
    out: dict[str, Any] = {"lmstudio": [], "ollama": [], "errors": []}
    async with httpx.AsyncClient() as client:
        try:
            models = await _lmstudio_models(client)
            models.sort(key=lambda m: m.get("state") != "loaded")
            out["lmstudio"] = [
                {"id": m["id"], "loaded": m.get("state") == "loaded", "vision": m.get("type") == "vlm"} for m in models
            ]
        except Exception as e:  # not running
            out["errors"].append(f"LM Studio: {type(e).__name__}")
        try:
            out["ollama"] = [{"id": n, "loaded": False, "vision": False} for n in await _ollama_models(client)]
        except Exception as e:
            out["errors"].append(f"Ollama: {type(e).__name__}")
    return out


async def resolve(req: dict[str, Any] | None = None) -> LLMConfig:
    """Pick the model to use (see module docstring)."""
    req = req or {}
    if req.get("base_url") and req.get("model"):
        return LLMConfig(_v1(req["base_url"]), req["model"], req.get("api_key", ""), "request", bool(req.get("vision")))
    env_url = os.environ.get("BLENDER_MCP_LLM_URL") or os.environ.get("OPENAI_API_BASE")
    env_model = os.environ.get("BLENDER_MCP_LLM_MODEL")
    if env_url and env_model:
        key = os.environ.get("BLENDER_MCP_LLM_KEY") or os.environ.get("OPENAI_API_KEY", "")
        return LLMConfig(_v1(env_url), env_model, key, "env", os.environ.get("BLENDER_MCP_LLM_VISION") == "1")
    async with httpx.AsyncClient() as client:
        try:
            loaded = [m for m in await _lmstudio_models(client) if m.get("state") == "loaded"]
            if loaded:
                m = loaded[0]
                return LLMConfig(_v1(LMSTUDIO), m["id"], "", "lmstudio", m.get("type") == "vlm")
        except Exception as e:
            logger.debug("LM Studio discovery: %s", e)
        try:
            names = await _ollama_models(client)
            if names:
                return LLMConfig(_v1(OLLAMA), names[0], "", "ollama", False)
        except Exception as e:
            logger.debug("Ollama discovery: %s", e)
    raise DepotError(
        "No language model found. Load a model in LM Studio or start Ollama, or pick one in Settings -> LLM.",
        status=503,
    )


async def chat(
    cfg: LLMConfig,
    system: str,
    user: str,
    image_png: bytes | None = None,
    max_tokens: int = 3000,
    json_schema: dict[str, Any] | None = None,
) -> str:
    """One chat completion; returns the reply text.

    With ``json_schema`` the server is asked for structured output (LM Studio, Ollama,
    OpenAI and vLLM constrain generation to it); a server that rejects the request
    is asked again without it.
    """
    if json_schema is not None:
        rf = {"type": "json_schema", "json_schema": {"name": "reply", "strict": False, "schema": json_schema}}
        try:
            return await _complete(cfg, system, user, image_png, max_tokens, rf)
        except DepotError as e:
            if "refused" not in str(e):
                raise
            logger.info("structured output refused by %s, retrying without it", cfg.base_url)
    return await _complete(cfg, system, user, image_png, max_tokens, None)


async def _complete(
    cfg: LLMConfig,
    system: str,
    user: str,
    image_png: bytes | None,
    max_tokens: int,
    response_format: dict[str, Any] | None,
) -> str:
    content: Any = user
    if image_png is not None:
        b64 = base64.b64encode(image_png).decode()
        content = [
            {"type": "text", "text": user},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
        ]
    body = {
        "model": cfg.model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
        "temperature": 0.3,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if response_format is not None:
        body["response_format"] = response_format
    headers = {"Authorization": f"Bearer {cfg.api_key}"} if cfg.api_key else {}
    try:
        async with httpx.AsyncClient() as client:
            r = await client.post(f"{cfg.base_url}/chat/completions", json=body, headers=headers, timeout=300)
    except httpx.HTTPError as e:
        raise DepotError(f"The model at {cfg.base_url} did not answer: {type(e).__name__}", status=502) from e
    if r.status_code >= 400:
        raise DepotError(f"The model refused the request ({r.status_code}): {r.text[:300]}", status=502)
    choices = r.json().get("choices") or [{}]
    return str((choices[0].get("message") or {}).get("content") or "")
