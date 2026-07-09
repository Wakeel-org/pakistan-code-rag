from __future__ import annotations

import json
import re

import httpx

from app.config import settings


def _backend() -> str:
    return settings.llm_backend.strip().lower()


def _ollama_client() -> httpx.Client:
    return httpx.Client(base_url=settings.ollama_host.rstrip("/"), timeout=600.0)


def _openai_client() -> httpx.Client:
    return httpx.Client(
        base_url=settings.openai_base_url.rstrip("/"),
        timeout=600.0,
        headers={"Authorization": f"Bearer {settings.openai_api_key}"},
    )


def _client() -> httpx.Client:
    return _openai_client() if _backend() == "openai" else _ollama_client()


def chat_stream(prompt: str, system: str | None = None):
    """Yield content tokens from the configured chat backend."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    if _backend() == "openai":
        with _openai_client() as http:
            with http.stream(
                "POST",
                "/chat/completions",
                json={
                    "model": settings.ollama_model,
                    "messages": messages,
                    "stream": True,
                },
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    payload = line[6:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        data = json.loads(payload)
                    except json.JSONDecodeError:
                        continue
                    chunk = data.get("choices", [{}])[0].get("delta", {}).get("content", "")
                    if chunk:
                        yield chunk
        return

    with _ollama_client() as http:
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

    if _backend() == "openai":
        with _openai_client() as http:
            resp = http.post(
                "/chat/completions",
                json={
                    "model": settings.ollama_model,
                    "messages": messages,
                    "stream": False,
                },
            )
            resp.raise_for_status()
            return (
                resp.json()
                .get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )

    with _ollama_client() as http:
        resp = http.post(
            "/api/chat",
            json={"model": settings.ollama_model, "messages": messages, "stream": False},
        )
        resp.raise_for_status()
        return resp.json().get("message", {}).get("content", "").strip()


def embed(query: str) -> list[float]:
    if _backend() == "openai":
        with _openai_client() as http:
            resp = http.post(
                "/embeddings",
                json={"model": settings.embed_model, "input": query},
            )
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]

    with _ollama_client() as http:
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
