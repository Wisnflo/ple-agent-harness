"""Model-agnostic streaming OpenAI-compatible client for PLE R32.

Supports:
- Gemini thought signatures (`extra_content`) preservation in streaming & non-streaming calls
- Anthropic Claude prompt caching (`cache_control`) via OpenAI-compatible gateway (ple/docs/models.md)
- Reasoning models (`reasoning_content`)
- Exponential backoff retries on 429 / 5xx / transient transport errors (never retries 400)
- Explicit context-overflow classification (`Overflow`)
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import os
import random
import re
import sys
from typing import Any


OVERFLOW_PATTERNS = (
    "context_length_exceeded",
    "maximum context length",
    "max_tokens",
    "too many tokens",
    "request too large",
    "payload too large",
    "input is too long",
    "prompt is too long",
    "exceeds the maximum",
    "context window",
)

TRANSIENT_HTTP_STATUSES = frozenset({408, 429, 500, 502, 503, 504})

# Gateways such as LiteLLM occasionally emit HTTP 404 when a worker pool
# momentarily trips its circuit breaker ("No worker available for model ...").
TRANSIENT_404_PATTERNS = (
    "no worker available",
    "all workers",
    "circuit breaker",
    "serviceunavailable",
    "service unavailable",
    "temporarily unavailable",
    "overloaded",
    "bad gateway",
    "gateway timeout",
    "try again",
)


class ModelError(RuntimeError):
    """Non-recoverable model call failure."""


class Overflow(ModelError):
    """Context window or payload size exceeded."""


@dataclass
class Reply:
    message: dict[str, Any]
    usage: dict[str, Any]
    finish: str


def _is_overflow(status: int, body: str) -> bool:
    if status == 413:
        return True
    low = (body or "").lower()
    return any(p in low for p in OVERFLOW_PATTERNS)


def _is_transient_http(status: int, body: str) -> bool:
    if status in TRANSIENT_HTTP_STATUSES:
        return True
    if status == 404:
        low = (body or "").lower()
        return any(p in low for p in TRANSIENT_404_PATTERNS)
    return False


def _parse_retry_after(headers: Any) -> float | None:
    if not headers:
        return None
    val = headers.get("retry-after") or headers.get("Retry-After")
    if not val:
        return None
    try:
        sec = float(str(val).strip())
        if sec > 0:
            return min(sec, 60.0)
    except ValueError:
        return None
    return None


def _apply_claude_cache_control(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mark stable prefix breakpoints for Claude models via OpenAI-compatible gateway."""
    if not messages:
        return messages
    out = [dict(m) for m in messages]
    marker = {"type": "ephemeral"}
    targets = []
    # Mark system prompt (0) and initial task anchor (1), plus the second-to-last message
    for idx in (0, 1, len(out) - 1):
        if 0 <= idx < len(out) and idx not in targets:
            targets.append(idx)
    for idx in targets:
        msg = out[idx]
        content = msg.get("content")
        if isinstance(content, str) and content:
            msg["content"] = [{"type": "text", "text": content, "cache_control": marker}]
        elif isinstance(content, list) and content:
            parts = [dict(p) if isinstance(p, dict) else p for p in content]
            for p in reversed(parts):
                if isinstance(p, dict) and p.get("type") == "text":
                    p["cache_control"] = marker
                    break
            msg["content"] = parts
    return out


class Model:
    """Stateless-per-call HTTPX OpenAI-compatible model client."""

    def __init__(self) -> None:
        self.base_url = (
            os.getenv("MODEL_BASE_URL")
            or os.getenv("OPENAI_BASE_URL")
            or "https://api.openai.com/v1"
        ).rstrip("/")
        self.key = (
            os.getenv("MODEL_API_KEY")
            or os.getenv("OPENAI_API_KEY")
            or ""
        )
        self.name = os.getenv("MODEL_NAME") or os.getenv("MODEL_API", "").split("/", 1)[-1] or "gpt-4o"
        self.stream = os.getenv("MODEL_STREAM", "1") == "1"
        self.timeout = float(os.getenv("MODEL_CALL_TIMEOUT_SEC", "300"))
        self.max_output = int(os.getenv("MAX_OUTPUT_TOKENS", "24576"))
        self.max_retries = int(os.getenv("A1_TRANSIENT_RETRY_MAX", "10"))
        self.backoff = float(os.getenv("A1_TRANSIENT_RETRY_BACKOFF_SEC", "2.0"))
        self.max_backoff = float(os.getenv("A1_TRANSIENT_RETRY_MAX_BACKOFF_SEC", "45.0"))
        self.reasoning_effort = (os.getenv("MODEL_REASONING_EFFORT") or "").strip()
        self.is_claude = "claude" in self.name.lower()
        self.retry_count = 0

    def _retry_delay(self, attempt: int, headers: Any = None) -> float:
        ra = _parse_retry_after(headers)
        if ra is not None:
            return ra
        base = min(self.max_backoff, self.backoff * (2 ** attempt))
        jitter = random.uniform(0.0, min(2.0, base * 0.15)) if base > 0 else 0.0
        return base + jitter

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        return headers

    def serialize(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        max_tokens: int | None = None,
        stream: bool | None = None,
    ) -> bytes:
        prepared = _apply_claude_cache_control(messages) if self.is_claude else messages
        payload: dict[str, Any] = {
            "model": self.name,
            "messages": prepared,
            "max_tokens": max_tokens or self.max_output,
            "stream": self.stream if stream is None else stream,
        }
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        if payload["stream"]:
            payload["stream_options"] = {"include_usage": True}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    def _parse_non_stream(self, data: dict[str, Any]) -> Reply:
        choices = data.get("choices") or []
        if not choices:
            raise ModelError("empty choices in model response")
        choice = choices[0]
        msg = choice.get("message") or {}
        finish = str(choice.get("finish_reason") or "stop")
        usage = data.get("usage") or {}
        return Reply(message=msg, usage=usage, finish=finish)

    async def _consume_sse(self, response: Any) -> Reply:
        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        tool_map: dict[int, dict[str, Any]] = {}
        usage: dict[str, Any] = {}
        finish = "stop"

        async for raw_line in response.aiter_lines():
            line = raw_line.strip()
            if not line or line.startswith(":"):
                continue
            if not line.startswith("data:"):
                continue
            chunk_str = line[5:].strip()
            if chunk_str == "[DONE]":
                break
            try:
                chunk = json.loads(chunk_str)
            except json.JSONDecodeError:
                continue
            if isinstance(chunk.get("usage"), dict) and chunk["usage"]:
                usage = chunk["usage"]
            choices = chunk.get("choices") or []
            if not choices:
                continue
            choice = choices[0]
            if choice.get("finish_reason"):
                finish = str(choice["finish_reason"])
            delta = choice.get("delta") or {}
            if delta.get("content"):
                content_parts.append(str(delta["content"]))
            if delta.get("reasoning_content"):
                reasoning_parts.append(str(delta["reasoning_content"]))
            for tc in delta.get("tool_calls") or []:
                idx = int(tc.get("index", len(tool_map)))
                slot = tool_map.setdefault(
                    idx,
                    {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                )
                if tc.get("id"):
                    slot["id"] = tc["id"]
                if tc.get("type"):
                    slot["type"] = tc["type"]
                if isinstance(tc.get("extra_content"), dict):
                    slot["extra_content"] = tc["extra_content"]
                fn = tc.get("function") or {}
                if fn.get("name"):
                    slot["function"]["name"] += str(fn["name"])
                if fn.get("arguments"):
                    slot["function"]["arguments"] += str(fn["arguments"])

        message: dict[str, Any] = {"role": "assistant", "content": "".join(content_parts)}
        if reasoning_parts:
            message["reasoning_content"] = "".join(reasoning_parts)
        if tool_map:
            message["tool_calls"] = [tool_map[i] for i in sorted(tool_map)]
        return Reply(message=message, usage=usage, finish=finish)

    async def decide(self, client: Any, payload_bytes: bytes, *, stream: bool | None = None) -> Reply:
        url = f"{self.base_url}/chat/completions"
        use_stream = self.stream if stream is None else stream
        last_err: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                if use_stream:
                    async with client.stream(
                        "POST",
                        url,
                        headers=self._headers(),
                        content=payload_bytes,
                        timeout=self.timeout,
                    ) as resp:
                        if resp.status_code >= 400:
                            body = (await resp.aread()).decode("utf-8", "replace")[:1000]
                            if _is_overflow(resp.status_code, body):
                                raise Overflow(f"HTTP {resp.status_code}: {body[:240]}")
                            if _is_transient_http(resp.status_code, body) and attempt < self.max_retries:
                                self.retry_count += 1
                                delay = self._retry_delay(attempt, getattr(resp, "headers", None))
                                print(
                                    f"[model] transient HTTP {resp.status_code} (retry {attempt + 1}/{self.max_retries} in {delay:.1f}s)",
                                    file=sys.stderr,
                                    flush=True,
                                )
                                await asyncio.sleep(delay)
                                continue
                            raise ModelError(f"HTTP {resp.status_code}: {body[:240]}")
                        return await self._consume_sse(resp)
                else:
                    resp = await client.post(
                        url,
                        headers=self._headers(),
                        content=payload_bytes,
                        timeout=self.timeout,
                    )
                    if resp.status_code >= 400:
                        body = resp.text[:1000]
                        if _is_overflow(resp.status_code, body):
                            raise Overflow(f"HTTP {resp.status_code}: {body[:240]}")
                        if _is_transient_http(resp.status_code, body) and attempt < self.max_retries:
                            self.retry_count += 1
                            delay = self._retry_delay(attempt, getattr(resp, "headers", None))
                            print(
                                f"[model] transient HTTP {resp.status_code} (retry {attempt + 1}/{self.max_retries} in {delay:.1f}s)",
                                file=sys.stderr,
                                flush=True,
                            )
                            await asyncio.sleep(delay)
                            continue
                        raise ModelError(f"HTTP {resp.status_code}: {body[:240]}")
                    return self._parse_non_stream(resp.json())
            except Overflow:
                raise
            except ModelError:
                raise
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                last_err = exc
                if attempt < self.max_retries:
                    self.retry_count += 1
                    delay = self._retry_delay(attempt)
                    print(
                        f"[model] transport error {type(exc).__name__} (retry {attempt + 1}/{self.max_retries} in {delay:.1f}s)",
                        file=sys.stderr,
                        flush=True,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise ModelError(f"transport_error:{type(exc).__name__}: {str(exc)[:200]}") from exc
        raise ModelError(f"retries_exhausted:{last_err}")

    def redact(self, text: str) -> str:
        if self.key and self.key in text:
            return text.replace(self.key, "[REDACTED]")
        return text
