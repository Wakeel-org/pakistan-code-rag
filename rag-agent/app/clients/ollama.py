from __future__ import annotations

import json
import re

import httpx

from app.config import settings


def _client() -> httpx.Client:
    return httpx.Client(base_url=settings.ollama_host.rstrip("/"), timeout=600.0)


def chat_stream(prompt: str, system: str | None = None):
    """Yield content tokens from Ollama streaming chat."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    with _client() as http:
        with http.stream(
            "POST",
            "/api/chat",
            json={"model": settings.ollama_model, "messages": messages, "stream": True},
        ) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                chunk = data.get("message", {}).get("content", "")
                if chunk:
                    yield chunk
                if data.get("done"):
                    break


def chat(prompt: str, system: str | None = None) -> str:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    with _client() as http:
        resp = http.post(
            "/api/chat",
            json={"model": settings.ollama_model, "messages": messages, "stream": False},
        )
        resp.raise_for_status()
        return resp.json().get("message", {}).get("content", "").strip()


def embed(query: str) -> list[float]:
    with _client() as http:
        resp = http.post(
            "/api/embed",
            json={"model": settings.embed_model, "input": [query]},
        )
        resp.raise_for_status()
        data = resp.json()
        embs = data.get("embeddings")
        if embs:
            return embs[0]
        r = http.post(
            "/api/embeddings",
            json={"model": settings.embed_model, "prompt": query},
        )
        r.raise_for_status()
        return r.json()["embedding"]


def parse_json_block(text: str) -> dict | list | None:
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    raw = m.group(1).strip() if m else text.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(raw[start : end + 1])
            except json.JSONDecodeError:
                return None
        return None
