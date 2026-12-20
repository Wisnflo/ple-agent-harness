# Reliability-First Dual-Role Agent Harness for PLE

Open-source autonomous physical engineering agent harness for **Physical-Engineering's Last Exam (PLE)**.

## Key Components
- **Time-first agent loop (`harness.py`)**: Honors the 6-hour per-task timeout via `session.time_left()` with midpoint initial deliverable scaffolding, wrap-up reservation, and serialized read-back verification.
- **Static KV-cacheable ACI (`tools.py`, `document_tool.py`)**: Parallel read-only tool execution (`<= 4` concurrent), direct MCP tool exposure (`<= 25` tools), and bounded outputs.
- **Two-stage context engineering (`context.py`)**: Batched tool-result clearing plus LLM-summarized compaction with deterministic fallback and vision LRU eviction.
- **Deliverable integrity guard (`delivery.py`, `delivery_probe.py`)**: Archive-aware target extraction, ZIP member-regression snapshot/restore, and Excel formula/cached-value validation.
- **Calibration-gated independent auditor (`harness.py`)**: Fresh-context QA audit with requirement coverage matrix and evidence-driven PASS/FAIL verdict.
- **Resilient multi-provider client (`model.py`)**: Preserves Gemini `thought_signature` across SSE streams, supports Claude `cache_control` breakpoints, and handles `5xx`/`429`/transient-`404` circuit-breaker backoff.

## Target Stage 2 Model & Local Dev Disclosure
- `submission.yaml`: `google-cloud/gemini-4-neon` (leaving `reasoning_effort` unset for native `XHIGH` reasoning).
- Local Dev `artifacts/` were generated with `openai-compatible/deepseek-flash` (4.1 Flash 1214) and a `deepseek-flash` judge across 24/29 official public Dev tasks (mean `0.3871`, 21/24 non-zero; 5 tasks encountered local macOS `linux/amd64` container startup timeouts).

## License
Apache-2.0 (see `LICENSE` and `LICENSE.ple-upstream`).
