"""Two-stage context engineering for PLE R32.

Architecture (Anthropic Effective Context Engineering + OpenHands LLMSummarizingCondenser + Codex):
1. Vision LRU: keeps at most A1_VISION_MAX_IMAGES (default 8) inline images; retires oldest to placeholders.
2. Stage 1 - Tool-Result Clearing (zero LLM cost): replaces bulky old `tool` outputs outside the
   recent working tail with concise tombstones, preserving KV-cacheable system+task prefix.
3. Stage 2 - LLM-Summarized Compaction (fallback to structured deterministic summary): summarizes
   middle history into a dense engineering handoff state block before hitting window/payload limits.
"""
from __future__ import annotations

import json
import os
from typing import Any

from model import Model, ModelError, Overflow


COMPACTION_SYSTEM_PROMPT = (
    "You are an engineering context compactor. Produce a dense, factual handoff state from the "
    "conversation history so the agent can continue seamlessly without repeating work or forgetting "
    "constraints. Preserve exact numbers, equations, file paths, parameter values, verification results, "
    "deliverable status, and unresolved defects. Do not invent facts."
)

COMPACTION_USER_TEMPLATE = (
    "Summarize the following engineering session history into these concise sections:\n"
    "1. Verified Requirements & Targets\n"
    "2. Key Discovered Facts, Parameters & File Paths\n"
    "3. Completed Work & On-Disk Deliverables\n"
    "4. Open Issues, Failed Attempts (do not repeat) & Exact Next Step\n\n"
    "--- HISTORY TO COMPACT ---\n{transcript}\n--- END ---"
)


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    """Fast conservative token estimator (~3.6 chars/token + image overhead)."""
    chars = 0
    images = 0
    for m in messages:
        content = m.get("content")
        if isinstance(content, str):
            chars += len(content)
        elif isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "image_url":
                    images += 1
                else:
                    chars += len(str(part.get("text") or ""))
        if m.get("tool_calls"):
            chars += len(json.dumps(m["tool_calls"], ensure_ascii=False))
        if m.get("reasoning_content"):
            chars += len(str(m["reasoning_content"]))
    return int(chars / 3.6) + images * 1200 + len(messages) * 8


def estimate_payload_bytes(messages: list[dict[str, Any]]) -> int:
    return len(json.dumps(messages, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _split_groups(middle: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Group assistant+tool messages so tool_call / tool_result pairs are never split."""
    groups: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for msg in middle:
        role = msg.get("role")
        if role == "tool":
            if cur:
                cur.append(msg)
            else:
                groups.append([msg])
        else:
            if cur:
                groups.append(cur)
            cur = [msg]
    if cur:
        groups.append(cur)
    return groups


def _render_for_compactor(groups: list[list[dict[str, Any]]], max_chars: int = 48000) -> str:
    lines: list[str] = []
    used = 0
    for grp in groups:
        for m in grp:
            role = m.get("role", "?")
            if role == "assistant":
                txt = str(m.get("content") or "").strip()
                if txt:
                    line = f"ASSISTANT: {txt[:1200]}"
                    lines.append(line)
                    used += len(line)
                for tc in m.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    line = f"CALL {fn.get('name', '?')}({str(fn.get('arguments') or '')[:400]})"
                    lines.append(line)
                    used += len(line)
            elif role == "tool":
                name = m.get("name") or "tool"
                txt = str(m.get("content") or "")
                line = f"RESULT[{name}]: {txt[:800]}"
                lines.append(line)
                used += len(line)
            elif role == "user":
                content = m.get("content")
                if isinstance(content, str):
                    line = f"USER: {content[:1000]}"
                else:
                    parts = [
                        p.get("text", "") if isinstance(p, dict) and p.get("type") == "text" else "[image]"
                        for p in (content or [])
                    ]
                    line = f"USER: {' '.join(parts)[:1000]}"
                lines.append(line)
                used += len(line)
            if used >= max_chars:
                lines.append("[... earlier lines truncated for compactor ...]")
                return "\n".join(lines)
    return "\n".join(lines)


def _deterministic_fallback_summary(groups: list[list[dict[str, Any]]]) -> str:
    """Structured fallback summary if LLM compaction is disabled or errors."""
    tool_counts: dict[str, int] = {}
    recent_notes: list[str] = []
    errors: list[str] = []
    for grp in groups:
        for m in grp:
            role = m.get("role")
            if role == "assistant":
                txt = str(m.get("content") or "").strip()
                if txt:
                    recent_notes.append(txt[:260])
                for tc in m.get("tool_calls") or []:
                    fn = (tc.get("function") or {}).get("name") or "tool"
                    tool_counts[fn] = tool_counts.get(fn, 0) + 1
            elif role == "tool":
                txt = str(m.get("content") or "")
                if '"ok":false' in txt or '"exit_code":1' in txt or "error" in txt.lower()[:120]:
                    errors.append(f"{m.get('name', 'tool')}: {txt[:180]}")
    lines = [
        "[Compacted Engineering History — Deterministic Fallback]",
        f"Compacted groups: {len(groups)} | Tool calls: {json.dumps(tool_counts, sort_keys=True)}",
    ]
    if recent_notes:
        lines.append("Key assistant observations:")
        for note in recent_notes[-6:]:
            lines.append(f"  - {note}")
    if errors:
        lines.append("Notable errors encountered:")
        for err in errors[-4:]:
            lines.append(f"  - {err}")
    return "\n".join(lines)


class ContextManager:
    """Manages vision LRU, Stage-1 Tool-Result Clearing, and Stage-2 LLM Compaction."""

    def __init__(self) -> None:
        self.window_tokens = int(os.getenv("A1_CONTEXT_WINDOW_TOKENS", "200000"))
        self.hard_bytes = int(os.getenv("A1_REQUEST_HARD_BYTES", "4000000"))
        self.tail_tokens = int(os.getenv("A1_CHECKPOINT_TAIL_TOKENS", "20000"))
        self.max_compactions = int(os.getenv("A1_CHECKPOINT_MAX_COMPACTIONS", "20"))
        self.max_images = int(os.getenv("A1_VISION_MAX_IMAGES", "8"))
        self.llm_compaction = os.getenv("R32_LLM_COMPACTION", "1") == "1"
        self.keep_clear_groups = int(os.getenv("R32_TOOL_CLEAR_KEEP_GROUPS", "6"))
        self.clear_count = 0
        self.compaction_count = 0
        self.llm_compaction_count = 0
        self.last_prompt_tokens = 0
        self._turns_since_clear = 999

    def enforce_vision_lru(self, messages: list[dict[str, Any]]) -> int:
        """Keep at most `self.max_images` active image_url blocks; retire oldest."""
        slots: list[tuple[int, int, str]] = []
        for mi, msg in enumerate(messages):
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            label = ""
            for pi, part in enumerate(content):
                if isinstance(part, dict) and part.get("type") == "text":
                    label = str(part.get("text") or "")[:80]
                elif isinstance(part, dict) and part.get("type") == "image_url":
                    slots.append((mi, pi, label or f"msg#{mi}"))
        excess = len(slots) - self.max_images
        if excess <= 0:
            return 0
        for mi, pi, label in slots[:excess]:
            messages[mi]["content"][pi] = {
                "type": "text",
                "text": f"[retired image to save context: {label}]",
            }
        return excess

    def clear_old_tool_results(self, messages: list[dict[str, Any]], *, min_bytes: int = 1200) -> int:
        """Stage 1: Replace bulky old tool outputs outside the recent tail with compact tombstones."""
        if len(messages) <= 4:
            return 0
        middle = messages[2:]
        groups = _split_groups(middle)
        if len(groups) <= self.keep_clear_groups:
            return 0
        cutoff = len(groups) - self.keep_clear_groups
        cleared = 0
        for grp in groups[:cutoff]:
            for m in grp:
                if m.get("role") != "tool":
                    continue
                content = str(m.get("content") or "")
                if len(content) < min_bytes or content.startswith("[cleared tool output:"):
                    continue
                tname = m.get("name") or "tool"
                m["content"] = f"[cleared tool output: {tname}, {len(content)} chars]"
                cleared += 1
        if cleared:
            self.clear_count += 1
        return cleared

    def needs_clear(self, messages: list[dict[str, Any]]) -> bool:
        if self._turns_since_clear < 8:
            return False
        toks = estimate_tokens(messages)
        b = estimate_payload_bytes(messages)
        return toks >= int(self.window_tokens * 0.70) or b >= int(self.hard_bytes * 0.65)

    def needs_compact(self, messages: list[dict[str, Any]]) -> bool:
        toks = max(self.last_prompt_tokens, estimate_tokens(messages))
        b = estimate_payload_bytes(messages)
        return toks >= int(self.window_tokens * 0.82) or b >= int(self.hard_bytes * 0.85)

    async def maintain(
        self,
        messages: list[dict[str, Any]],
        model: Model | None = None,
        client: Any = None,
        *,
        force_compact: bool = False,
        manifest: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Run vision LRU -> batched Stage-1 Tool-Result Clearing -> Stage-2 LLM Compaction."""
        self._turns_since_clear += 1
        self.enforce_vision_lru(messages)
        if force_compact or self.needs_clear(messages):
            cleared = self.clear_old_tool_results(messages, min_bytes=600 if force_compact else 1200)
            if cleared:
                self._turns_since_clear = 0
                self.last_prompt_tokens = 0
        if not force_compact and not self.needs_compact(messages):
            return messages
        if self.compaction_count >= self.max_compactions:
            return messages
        return await self.compact(messages, model=model, client=client, manifest=manifest)

    async def compact(
        self,
        messages: list[dict[str, Any]],
        model: Model | None = None,
        client: Any = None,
        *,
        manifest: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Stage 2: Compact middle history using LLM summarization with deterministic fallback."""
        if len(messages) <= 4:
            return messages
        prefix = messages[:2]  # system prompt + Turn-0 task anchor
        groups = _split_groups(messages[2:])
        if len(groups) <= 2:
            return messages

        # Keep recent tail within tail_tokens budget (at least 2 groups)
        tail_groups: list[list[dict[str, Any]]] = []
        tail_tok = 0
        for grp in reversed(groups):
            g_tok = estimate_tokens(grp)
            if tail_groups and len(tail_groups) >= 2 and tail_tok + g_tok > self.tail_tokens:
                break
            tail_groups.append(grp)
            tail_tok += g_tok
        tail_groups.reverse()

        drop_count = len(groups) - len(tail_groups)
        if drop_count <= 0:
            # Force drop oldest half if a single giant group caused overflow
            drop_count = max(1, len(groups) // 2)
            tail_groups = groups[drop_count:]

        dropped = groups[:drop_count]
        summary_text = ""

        if self.llm_compaction and model is not None and client is not None:
            transcript = _render_for_compactor(dropped)
            comp_msgs = [
                {"role": "system", "content": COMPACTION_SYSTEM_PROMPT},
                {"role": "user", "content": COMPACTION_USER_TEMPLATE.format(transcript=transcript)},
            ]
            try:
                payload = model.serialize(comp_msgs, tools=None, max_tokens=2048, stream=False)
                reply = await model.decide(client, payload, stream=False)
                candidate = str((reply.message or {}).get("content") or "").strip()
                if len(candidate) >= 40:
                    summary_text = candidate
                    self.llm_compaction_count += 1
            except (Overflow, ModelError, Exception):
                summary_text = ""

        if not summary_text:
            summary_text = _deterministic_fallback_summary(dropped)

        manifest_block = ""
        if manifest:
            manifest_block = "\n\nCurrent On-Disk Deliverable Manifest:\n" + json.dumps(
                manifest, ensure_ascii=False, indent=2
            )[:3000]

        checkpoint_msg = {
            "role": "user",
            "content": (
                f"[CONTEXT CHECKPOINT #{self.compaction_count + 1} — "
                f"{drop_count} earlier turns summarized]\n"
                f"{summary_text}{manifest_block}\n"
                "[Continue seamlessly from this state without repeating completed work.]"
            ),
        }

        self.compaction_count += 1
        self.last_prompt_tokens = 0
        new_messages = list(prefix) + [checkpoint_msg]
        for grp in tail_groups:
            new_messages.extend(grp)
        return new_messages
