# PLE Agent Harness — R32 Frontier Synthesis (`ple-agent-harness-r32`)

Open-source autonomous physical engineering agent harness for **Physical-Engineering's Last Exam (PLE)**.

## Key Components
- **Time-first agent loop (`harness.py`)**: Honors the 6-hour per-task timeout via `session.time_left()` with midpoint V1 deliverable gating, packaging lockout, and serialized read-back verification.
- **Static KV-cacheable ACI (`tools.py`, `document_tool.py`)**: Parallel read-only tool execution (`<= 4` concurrent), direct MCP tool exposure (`<= 25` tools), and bounded outputs.
- **Two-stage context engineering (`context.py`)**: Batched tool-result clearing plus LLM-summarized compaction with deterministic fallback and vision LRU eviction.
- **Deliverable integrity guard (`delivery.py`, `delivery_probe.py`)**: Archive-aware target extraction, ZIP member-regression snapshot/restore, and Excel formula/cached-value validation.
- **Clean-slate independent evaluator (`harness.py`)**: Fresh-context QA audit with requirement coverage matrix and evidence-driven PASS/FAIL verdict.
- **Resilient multi-provider client (`model.py`)**: Preserves Gemini `thought_signature` across SSE streams, supports Claude `cache_control` breakpoints, and handles 5xx/429/transient-404 circuit-breaker backoff.

## Target Stage 2 Model
- `submission.yaml`: `google-cloud/gemini-4-neon`
- Local Dev `artifacts/` generated with `openai-compatible/deepseek-flash` (4.1 Flash 1214) and `deepseek-flash` judge across 24/29 official public Dev tasks (mean `0.3871`, 21/24 non-zero; 5 tasks hit local macOS amd64 container startup timeouts).

## License
Apache-2.0 (see `LICENSE` and `LICENSE.ple-upstream`).
