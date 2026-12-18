"""Main R32 Frontier Synthesis Harness for PLE competition.

Combines:
- Time-first loop (honors 6h official timeout via session.time_left(), high safety turn fuse)
- Static KV-cacheable system prompt & tool list (zero mid-run schema mutation)
- Parallel execution of read-only tool batches (<= 4 concurrent, honoring 8 in-flight limit)
- Mutation-only deliverable observation + ZIP member-regression & Excel formula-error protection
- Two-stage context engineering (Tool-Result Clearing + LLM-Summarized Compaction)
- Clean-Slate Independent Evaluator loop (Anthropic Generator-Evaluator separation)
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from typing import Any

from context import ContextManager
from delivery import Delivery
from model import Model, ModelError, Overflow
from taskbridge import Cancelled
from tools import ToolBox


log = logging.getLogger("r32.harness")


GENERATOR_SYSTEM_PROMPT = """You are an expert physical engineering agent solving a real-world engineering task inside a Linux workspace.

Core operating rules:
1. Ground every calculation, code check, and deliverable in the actual workspace files. Extract key specs, parameters, and constraints once into a concise `/tmp/design_notes.md` so you never waste turns re-reading the same PDFs/DOCXs. Use `render_page` to visually inspect PDF drawings, schematics, and generated figures whenever visual layout or dimensions matter.
2. Write clean, modular Python scripts in `/tmp` or workspace scratch for numerical calculations, optimization, CAD/BIM/DXF generation, and Excel/report generation. Always run independent serialized read-back verification on outputs—NEVER rely solely on a generator script's own in-memory self-check printouts. Execute any deliverable script into a fresh output path and re-open the serialized file(s) from disk with the domain parser (e.g., `ifcopenshell` world-space placements/geometry bounding boxes, `ezdxf`, `openpyxl(..., data_only=True)`, `zipfile`, `pypdf`) to verify actual on-disk units, world-space coordinate scale, physical order-of-magnitude sanity (counts, dimensions, totals, balances), zero Excel formula errors (`#REF!`/`#DIV/0!`/`#N/A`), and non-empty CAD/ZIP members.
3. Ship a complete, structurally valid V1 deliverable to the required output path BEFORE the midpoint of your budget, then iterate to refine calculations and resolve constraints. If a strict optimization/sizing solver returns zero feasible candidates, never crash or leave outputs empty—diagnose the binding constraint(s) and fall back to the minimum-violation (nearest-feasible) engineering design so all required drawings, workbooks, and reports are fully populated. Never overwrite a complete multi-file archive with a partial or empty-shell archive.
4. Keep tool calls focused; you may issue multiple read-only calls (`read_file`, `find_files`, `grep_files`, `render_page`) in parallel to inspect files faster.
5. When all required deliverables are written and verified on disk, stop calling tools and provide a concise final summary of the deliverables and verification checks performed."""


EVALUATOR_SYSTEM_PROMPT = """You are an independent, skeptical engineering QA reviewer auditing on-disk deliverables in a clean context.

Your mandatory audit protocol:
1. REQUIREMENT COVERAGE MATRIX: Extract every explicit and implicit requirement from the Task Instruction — exact output paths/ZIP members, required sections/tables/sheets/drawings, governing codes/standards, quantitative calculations/units/boundary conditions, referenced workspace source files (emails, RFIs, addenda, logs, specs, data), and formatting/letterhead/sign-off/schema rules.
2. PRIMARY-SOURCE CROSS-CHECK & SERIALIZED READ-BACK: Inspect BOTH the actual deliverables on disk AND the key primary workspace source files using read-only tools (`read_file`, `find_files`, `grep_files`, `render_page`) and independent verification scripts (`exec` — DO NOT modify or delete deliverables). NEVER trust a generator script's own in-memory self-check stdout: if the deliverable is a generator script (e.g., `solution.py`) or structured engineering file (`.ifc`, `.dxf`, `.xlsx`, `.csv`, `.json`, `.zip`), run the script to a fresh `/tmp` path and re-parse the serialized output from disk with the domain parser to verify actual serialized units, world-space coordinates/bounding boxes, entity/member counts, zero Excel formula errors or uncached formulas, and physical order-of-magnitude sanity (e.g., catching 1000x mm-vs-m unit collapse, empty layers, or implausible quantity/cost spikes) alongside substantive engineering reconciliation against source files.
3. OBJECTIVE, EVIDENCE-DRIVEN VERDICT: Do NOT rubber-stamp PASS merely because a file exists or reads smoothly, and do NOT invent defects or overturn well-supported engineering conclusions over pedantic re-interpretation. Flag VERDICT: FAIL only for concrete, verifiable issues: missing prompt requirements, missed governing standards/addenda/emails/RFIs, arithmetic/unit/scale/formula errors, structural/schema defects, or direct contradictions with primary source files.
4. Finish within your turn budget starting with either:
   VERDICT: PASS
   or
   VERDICT: FAIL
   followed by a concise requirement-check summary and (for FAIL) a numbered list of concrete, actionable defects (requirement + file path + exact source/deliverable evidence + what must be fixed)."""


VERDICT_RE = re.compile(r"^\s*VERDICT\s*:\s*(PASS|FAIL)\b", re.IGNORECASE | re.MULTILINE)


def _time_left(session: Any) -> float:
    fn = getattr(session, "time_left", None)
    if callable(fn):
        try:
            val = fn()
            return 21600.0 if val is None else float(val)
        except Exception:
            return 3600.0
    return 3600.0


async def _report_usage(session: Any, model_name: str, usage: dict[str, Any]) -> None:
    fn = getattr(session, "usage", None)
    if not callable(fn) or not isinstance(usage, dict) or not usage:
        return
    in_tok = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
    out_tok = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
    details = usage.get("prompt_tokens_details") or {}
    cache_tok = int(
        usage.get("cache_read_input_tokens")
        or (details.get("cached_tokens") if isinstance(details, dict) else 0)
        or 0
    )
    try:
        await fn(model_name, input_tokens=in_tok, output_tokens=out_tok, cache_read_tokens=cache_tok)
    except Exception:
        pass


def _parse_verdict(text: str) -> str:
    m = VERDICT_RE.search(text or "")
    if m:
        return m.group(1).upper()
    low = (text or "").lower()
    if "verdict: fail" in low or "critical defect" in low:
        return "FAIL"
    return "PASS"


def _is_locked_exploration_call(tc: dict[str, Any], targets: list[str]) -> bool:
    """Return True when a pure read-only tool targets input source docs (outside /tmp and target deliverables)."""
    fn = tc.get("function") or {}
    name = fn.get("name") or ""
    if name not in ("read_file", "find_files", "grep_files", "render_page"):
        return False
    raw_args = str(fn.get("arguments") or "").lower()
    if "/tmp/" in raw_args or '"/tmp"' in raw_args:
        return False
    for t in targets:
        base = t.rsplit("/", 1)[-1].lower()
        if base and base in raw_args:
            return False
    return True


async def _execute_tool_batch(
    toolbox: ToolBox,
    tool_calls: list[dict[str, Any]],
    parallel_limit: int,
    *,
    lockout_reason: str | None = None,
    lockout_targets: list[str] | None = None,
) -> tuple[list[tuple[dict[str, Any], str, dict[str, Any] | None, bool]], bool, int]:
    """Execute read-only tool calls concurrently (bounded) and mutating calls sequentially."""
    targets = lockout_targets or []
    blocked_indices: set[int] = set()
    if lockout_reason:
        for idx, tc in enumerate(tool_calls):
            if _is_locked_exploration_call(tc, targets):
                blocked_indices.add(idx)

    any_mutating = any(
        idx not in blocked_indices and toolbox.is_mutating((tc.get("function") or {}).get("name", ""))
        for idx, tc in enumerate(tool_calls)
    )
    all_read_only = (
        len(tool_calls) > 1
        and not blocked_indices
        and all(
            toolbox.is_read_only((tc.get("function") or {}).get("name", ""))
            for tc in tool_calls
        )
    )

    if all_read_only:
        sem = asyncio.Semaphore(max(1, parallel_limit))

        async def _run_one(tc: dict[str, Any]) -> tuple[dict[str, Any], str, dict[str, Any] | None, bool]:
            fn = tc.get("function") or {}
            async with sem:
                out, img, err = await toolbox.run(fn.get("name", ""), fn.get("arguments", "{}"))
                return tc, out, img, err

        results = list(await asyncio.gather(*(_run_one(tc) for tc in tool_calls)))
        return results, False, 0

    results = []
    for idx, tc in enumerate(tool_calls):
        if idx in blocked_indices and lockout_reason:
            results.append((tc, lockout_reason, None, True))
            continue
        fn = tc.get("function") or {}
        out, img, err = await toolbox.run(fn.get("name", ""), fn.get("arguments", "{}"))
        results.append((tc, out, img, err))
    return results, any_mutating, len(blocked_indices)


async def _run_clean_slate_audit(
    *,
    session: Any,
    model: Model,
    client: Any,
    toolbox: ToolBox,
    instruction: str,
    manifest: dict[str, Any],
    max_turns: int,
    parallel_limit: int,
    reserve_sec: float,
) -> tuple[str, str]:
    """Run an independent Clean-Slate Evaluator in a fresh context."""
    eval_schemas = toolbox.evaluator_schemas()
    eval_ctx = ContextManager()
    manifest_json = json.dumps(manifest, ensure_ascii=False, indent=2)[:6000]
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": EVALUATOR_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Task Instruction:\n"
                f"{instruction}\n\n"
                "Current On-Disk Deliverable Manifest:\n"
                f"{manifest_json}\n\n"
                "Audit the deliverables on disk now and output VERDICT: PASS or VERDICT: FAIL."
            ),
        },
    ]

    last_text = ""
    for turn in range(1, max_turns + 1):
        if _time_left(session) <= reserve_sec:
            break
        messages = await eval_ctx.maintain(messages, model=model, client=client)
        payload = model.serialize(messages, tools=eval_schemas, max_tokens=4096)
        try:
            reply = await model.decide(client, payload)
        except Overflow:
            messages = await eval_ctx.maintain(messages, model=model, client=client, force_compact=True)
            payload = model.serialize(messages, tools=eval_schemas, max_tokens=4096)
            reply = await model.decide(client, payload)
        except ModelError:
            break

        msg = reply.message or {"role": "assistant", "content": ""}
        messages.append(msg)
        last_text = str(msg.get("content") or "")
        tcalls = msg.get("tool_calls") or []
        if not tcalls:
            return _parse_verdict(last_text), last_text

        results, _, _ = await _execute_tool_batch(toolbox, tcalls, parallel_limit)
        images: list[dict[str, Any]] = []
        for tc, out, img, _ in results:
            fn = tc.get("function") or {}
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.get("id") or "call",
                    "name": fn.get("name") or "tool",
                    "content": out,
                }
            )
            if img:
                images.append(img)
        if images:
            parts: list[dict[str, Any]] = []
            for img in images:
                parts.append({"type": "text", "text": f"Rendered image: {img['label']}"})
                parts.append({"type": "image_url", "image_url": {"url": img["image_url"]}})
            messages.append({"role": "user", "content": parts})

        if turn == max_turns - 1:
            messages.append(
                {
                    "role": "user",
                    "content": "Final audit turn: stop calling tools and output VERDICT: PASS or VERDICT: FAIL with defects.",
                }
            )

    return _parse_verdict(last_text), last_text or "VERDICT: PASS (audit budget reached)"


async def solve(
    session: Any,
    *,
    model: Model | None = None,
    http_client: Any = None,
) -> dict[str, Any]:
    """Solve one PLE task over a TaskBridge session."""
    started = time.monotonic()
    workdir = getattr(session, "workdir", "/work") or "/work"
    instruction = str(getattr(session, "instruction", "") or "")

    max_turns = int(os.getenv("MAX_TURNS", "200"))
    reserve_wrapup_sec = float(os.getenv("RESERVE_WRAPUP_SEC", "120"))
    parallel_limit = int(os.getenv("R32_PARALLEL_READ_LIMIT", "4"))
    max_audit_rounds = int(os.getenv("R32_MAX_AUDIT_ROUNDS", "2"))
    audit_max_turns = int(os.getenv("R32_AUDIT_MAX_TURNS", "16"))
    audit_min_sec = float(os.getenv("R32_AUDIT_MIN_REMAINING_SEC", "300"))
    stall_limit = int(os.getenv("R32_STALL_FAILURE_STREAK", "4"))
    early_deliv_turn = max(25, int(max_turns * float(os.getenv("R32_EARLY_DELIVERY_TURN_FRAC", "0.45"))))
    wrapup_reserve_turns = max(10, int(os.getenv("R32_WRAPUP_RESERVE_TURNS", "20")))
    pack_lockout_turns = max(8, int(os.getenv("R32_PACK_LOCKOUT_TURNS", "22")))

    mdl = model or Model()
    toolbox = ToolBox(session, workdir)
    delivery = Delivery(session, instruction, workdir)
    ctx = ContextManager()

    await toolbox.initialize()
    ws_map, _ = await asyncio.gather(
        toolbox.workspace_map(limit=100),
        delivery.observe(0),
    )

    targets_line = (
        "Detected target deliverables: " + ", ".join(delivery.targets)
        if delivery.targets
        else "Check the task instruction carefully for exact required output filenames and paths."
    )
    anchor_text = (
        f"{instruction}\n\n"
        f"{targets_line}\n\n"
        f"Initial Workspace Inventory:\n{ws_map}"
    )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": GENERATOR_SYSTEM_PROMPT},
        {"role": "user", "content": anchor_text},
    ]

    turns_used = 0
    audit_rounds = 0
    failure_streak = 0
    stop_reason = "completed"
    early_nudged = False
    wrapup_nudged = False
    pack_lockout_hits = 0
    last_assistant_text = ""
    obs: dict[str, Any] = {"state": "UNKNOWN", "errors": [], "warnings": []}

    owns_client = http_client is None
    if owns_client:
        import httpx
        client = httpx.AsyncClient()
    else:
        client = http_client

    def _should_probe(tcalls_list: list[dict[str, Any]], cur_turn: int) -> bool:
        if cur_turn % 15 == 0:
            return True
        hints = ("output", "submission", ".zip", ".xlsx", ".dxf", ".pdf", ".docx", ".csv", ".json")
        target_basenames = tuple(t.rsplit("/", 1)[-1].lower() for t in delivery.targets)
        for tc in tcalls_list:
            fn = tc.get("function") or {}
            name = fn.get("name") or ""
            raw_a = str(fn.get("arguments") or "").lower()
            if name in ("write_file", "edit_file"):
                if "/tmp/" not in raw_a or any(b in raw_a for b in target_basenames):
                    return True
            elif name == "exec":
                if any(b in raw_a for b in target_basenames) or any(h in raw_a for h in hints):
                    return True
        return False

    try:
        for turn in range(1, max_turns + 1):
            turns_used = turn
            remaining = _time_left(session)
            if remaining <= reserve_wrapup_sec:
                stop_reason = "time_reserve_reached"
                break
            if (
                not early_nudged
                and turn >= early_deliv_turn
                and delivery.targets
                and obs.get("state") != "VALID"
            ):
                early_nudged = True
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"[Progress Milestone — Turn {turn}/{max_turns}, ~{int(remaining)}s left] "
                            f"Required deliverables ({', '.join(delivery.targets)}) are not yet valid on disk. "
                            "Stop open-ended exploration: assemble and write a complete, structurally valid V1 "
                            "deliverable now using your best current engineering solution, then iterate to refine it."
                        ),
                    }
                )
            elif (
                early_nudged
                and turn < max_turns - wrapup_reserve_turns
                and (turn - early_deliv_turn) % 15 == 0
                and delivery.targets
                and obs.get("state") != "VALID"
            ):
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"[V1 Deliverable Gate — Turn {turn}/{max_turns}, ~{int(remaining)}s left] "
                            f"Required deliverables ({', '.join(delivery.targets)}) are still {obs.get('state')}. "
                            "Pause extra source reading and ship a complete, structurally valid V1 to disk now; "
                            "refine calculations after V1 is safely packaged."
                        ),
                    }
                )
            if (
                not wrapup_nudged
                and (remaining <= max(600.0, reserve_wrapup_sec * 4) or turn >= max_turns - wrapup_reserve_turns)
            ):
                wrapup_nudged = True
                state_note = (
                    f"CURRENTLY {obs.get('state')} — MUST BE WRITTEN NOW"
                    if delivery.targets and obs.get("state") != "VALID"
                    else "verify and finalize"
                )
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"[Wrap-Up Window — Turn {turn}/{max_turns}, ~{int(remaining)}s left] "
                            f"Deliverables status: {state_note}. "
                            "Package all required files into the exact deliverable path(s), verify structure/formulas/members, "
                            "and stop calling tools once verified so QA audit can run."
                        ),
                    }
                )
            # Persistent 1-line tail countdown in the last 12 turns ONLY while deliverables are still not VALID
            if (
                turn >= max_turns - 12
                and delivery.targets
                and obs.get("state") != "VALID"
                and turn > max_turns - wrapup_reserve_turns
            ):
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"[Status: Turn {turn}/{max_turns}, {max_turns - turn} left | Deliverables: {obs.get('state')}] "
                            "Stop debugging loops — generate and package all required deliverables now (use best/nearest-feasible "
                            "design if strict solver has 0 feasible candidates)."
                        ),
                    }
                )

            messages = await ctx.maintain(
                messages,
                model=mdl,
                client=client,
                manifest=delivery.manifest() if delivery.targets else None,
            )

            payload = mdl.serialize(messages, tools=toolbox.schemas)
            try:
                reply = await mdl.decide(client, payload)
            except Overflow:
                messages = await ctx.maintain(
                    messages,
                    model=mdl,
                    client=client,
                    force_compact=True,
                    manifest=delivery.manifest() if delivery.targets else None,
                )
                payload = mdl.serialize(messages, tools=toolbox.schemas)
                reply = await mdl.decide(client, payload)
            except ModelError as exc:
                stop_reason = f"model_error:{exc}"
                log.warning("Model error on turn %d: %s", turn, mdl.redact(str(exc)))
                break

            usage = reply.usage or {}
            if usage.get("prompt_tokens"):
                ctx.last_prompt_tokens = int(usage["prompt_tokens"])
            await _report_usage(session, mdl.name, usage)

            msg = reply.message or {"role": "assistant", "content": ""}
            messages.append(msg)
            last_assistant_text = str(msg.get("content") or "").strip()
            tcalls = msg.get("tool_calls") or []

            if not tcalls:
                # Generator believes task is complete — run delivery check + Clean-Slate Evaluator
                if delivery.targets:
                    obs = await delivery.observe(turn, force=True)
                    if obs.get("errors") or obs.get("member_regression"):
                        issues = "; ".join((obs.get("errors") or []) + (obs.get("warnings") or []))
                        messages.append(
                            {
                                "role": "user",
                                "content": (
                                    f"[Deliverable Check Failed] {issues}\n"
                                    "Fix these deliverable issues on disk before finishing."
                                ),
                            }
                        )
                        continue

                if (
                    audit_rounds < max_audit_rounds
                    and _time_left(session) > audit_min_sec
                    and turn < max_turns - 2
                ):
                    audit_rounds += 1
                    verdict, feedback = await _run_clean_slate_audit(
                        session=session,
                        model=mdl,
                        client=client,
                        toolbox=toolbox,
                        instruction=instruction,
                        manifest=delivery.manifest(),
                        max_turns=audit_max_turns,
                        parallel_limit=parallel_limit,
                        reserve_sec=reserve_wrapup_sec,
                    )
                    if verdict == "FAIL":
                        messages.append(
                            {
                                "role": "user",
                                "content": (
                                    f"[Independent QA Audit #{audit_rounds} — FAIL]\n"
                                    f"{feedback[:3500]}\n\n"
                                    "Address these verified defects on disk, re-verify, and confirm completion."
                                ),
                            }
                        )
                        continue

                stop_reason = "completed"
                break

            lockout_reason: str | None = None
            if (
                delivery.targets
                and obs.get("state") != "VALID"
                and (turn >= max_turns - pack_lockout_turns or remaining <= max(720.0, reserve_wrapup_sec * 5))
            ):
                lockout_reason = (
                    f"[PACKAGING LOCKOUT — Turn {turn}/{max_turns}, {max_turns - turn} turns left] "
                    f"Deliverables ({', '.join(delivery.targets)}) are still {obs.get('state')}. "
                    "Reading workspace input documents is locked until a valid V1 deliverable is written on disk. "
                    "Use write_file/edit_file/exec with your existing notes/scripts (and nearest-feasible fallback if a strict "
                    "solver has 0 feasible candidates) to package now."
                )
            results, any_mutating, blocked_cnt = await _execute_tool_batch(
                toolbox,
                tcalls,
                parallel_limit,
                lockout_reason=lockout_reason,
                lockout_targets=delivery.targets,
            )
            pack_lockout_hits += blocked_cnt
            batch_errors = 0
            images: list[dict[str, Any]] = []
            for tc, out, img, is_err in results:
                fn = tc.get("function") or {}
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.get("id") or "call",
                        "name": fn.get("name") or "tool",
                        "content": out,
                    }
                )
                if is_err:
                    batch_errors += 1
                if img:
                    images.append(img)

            if batch_errors == len(results):
                failure_streak += 1
            else:
                failure_streak = 0

            extra_user_parts: list[dict[str, Any]] = []
            for img in images:
                extra_user_parts.append({"type": "text", "text": f"Rendered image: {img['label']}"})
                extra_user_parts.append({"type": "image_url", "image_url": {"url": img["image_url"]}})

            # Smart mutation-gated deliverable observation (avoids hundreds of redundant probes)
            if any_mutating and delivery.targets and _should_probe(tcalls, turn):
                obs = await delivery.observe(turn)
                if obs.get("member_regression") or obs.get("warnings"):
                    warn_txt = " | ".join(obs.get("warnings") or [])
                    extra_user_parts.append(
                        {
                            "type": "text",
                            "text": f"[Deliverable Guard Warning] {warn_txt}",
                        }
                    )

            if failure_streak >= stall_limit:
                failure_streak = 0
                extra_user_parts.append(
                    {
                        "type": "text",
                        "text": (
                            "[Diagnostic Nudge] Several consecutive tool calls failed. "
                            "Step back, verify file paths/inputs/constraints, and try a cleaner approach."
                        ),
                    }
                )

            if extra_user_parts:
                if len(extra_user_parts) == 1 and extra_user_parts[0]["type"] == "text":
                    messages.append({"role": "user", "content": extra_user_parts[0]["text"]})
                else:
                    messages.append({"role": "user", "content": extra_user_parts})
        else:
            stop_reason = "max_turns_reached"

    except Cancelled:
        stop_reason = "cancelled"
        raise
    finally:
        final_deliv = await delivery.finalize()
        if owns_client:
            await client.aclose()

    stats = {
        "stop_reason": stop_reason,
        "turns": turns_used,
        "elapsed_sec": round(time.monotonic() - started, 2),
        "audit_rounds": audit_rounds,
        "clear_count": ctx.clear_count,
        "compaction_count": ctx.compaction_count,
        "llm_compaction_count": ctx.llm_compaction_count,
        "pack_lockout_hits": pack_lockout_hits,
        "delivery": final_deliv,
        "mcp_mode": toolbox.mcp_mode,
        "retry_count": mdl.retry_count,
    }
    setattr(session, "_r32_stats", stats)
    log_fn = getattr(session, "log", None)
    if callable(log_fn):
        try:
            await log_fn("r32_stats: " + json.dumps(stats, ensure_ascii=False))
        except Exception:
            pass
    final_msg = last_assistant_text or f"Completed ({stop_reason}, turns={turns_used}, delivery={final_deliv.get('state')})"
    if hasattr(session, "final_message"):
        session.final_message = final_msg
    return final_msg
