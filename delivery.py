"""Host-side deliverable observer, manifest builder, and atomic snapshot guard."""
from __future__ import annotations

import json
from pathlib import Path
import posixpath
import re
import shlex
from typing import Any
from uuid import uuid4

from taskbridge import Cancelled, TaskError


DELIVERABLE_EXTS = (
    "zip", "xlsx", "xlsm", "xls", "docx", "pdf", "dxf", "csv", "tsv",
    "json", "geojson", "md", "txt", "xml", "svg", "pptx", "png", "jpg",
    "jpeg", "html", "htm", "py", "yaml", "yml", "tgz", "gz",
)
EXT_PATTERN = "|".join(DELIVERABLE_EXTS)
PATH_RE = re.compile(
    rf"(?:^|[\s`\"'(])([A-Za-z0-9_./-]{{1,220}}\.(?:{EXT_PATTERN}))(?=[\s`\"'),:;]|$|\.(?:\s|$))",
    re.IGNORECASE,
)
OUTPUT_CUE_RE = re.compile(
    r"\b(?:deliverable|output|submit|submission|save|write|create|produce|generate|export|package|report|workbook|drawing|schedule|zip|archive)\b",
    re.IGNORECASE,
)


INPUT_PRE_RE = re.compile(
    r"\b(?:read|reads|reading|from|given|input|inputs|inspect|parse|using|based\s+on|see|refer\s+to|provided\s+in|found\s+in)\b",
    re.IGNORECASE,
)
OUTPUT_PRE_RE = re.compile(
    r"\b(?:deliverable|deliverables|output|outputs|submit|submission|save|saved|write|written|create|produce|generate|export|package|report|workbook|drawing|schedule|zip|archive)\b",
    re.IGNORECASE,
)


def extract_target_paths(instruction: str, workdir: str) -> list[str]:
    """Conservatively extract explicitly named output paths from task instruction."""
    root = workdir.rstrip("/")
    root_rel = root.lstrip("/")
    candidates: list[str] = []
    seen: set[str] = set()
    for line in (instruction or "").splitlines():
        has_cue = bool(OUTPUT_CUE_RE.search(line))
        for m in PATH_RE.finditer(line):
            raw = m.group(1).strip().lstrip("./")
            if not raw or "://" in raw or "*" in raw or "{" in raw or "}" in raw:
                continue
            if root and raw.startswith(root + "/"):
                raw = raw[len(root) + 1:]
            elif root_rel and raw.startswith(root_rel + "/"):
                raw = raw[len(root_rel) + 1:]
            if raw.startswith("/"):
                continue
            norm = posixpath.normpath(raw)
            if norm.startswith("..") or norm == ".":
                continue
            low = norm.lower()
            explicit_out_dir = (
                low.startswith(("output/", "outputs/", "deliverables/", "submission"))
                or low.endswith("submission.zip")
                or "/output/" in low
                or "/outputs/" in low
                or "/deliverables/" in low
            )
            before = line[max(0, m.start() - 70):m.start()]
            # Skip paths immediately governed by input verbs unless in an explicit output directory
            if not explicit_out_dir:
                in_m = list(INPUT_PRE_RE.finditer(before))
                out_m = list(OUTPUT_PRE_RE.finditer(before))
                if in_m and (not out_m or in_m[-1].end() > out_m[-1].end()):
                    continue
                if not (has_cue and (out_m or not in_m)):
                    continue
            if norm not in seen:
                seen.add(norm)
                candidates.append(norm)

    # If an archive deliverable (.zip/.tgz) is required, bare filenames without '/'
    # are almost always archive members listed in the spec rather than standalone root files.
    archives = [c for c in candidates if c.lower().endswith((".zip", ".tgz", ".gz"))]
    if archives:
        filtered = [c for c in candidates if "/" in c or c in archives]
        if filtered:
            candidates = filtered
    return candidates[:24]


class Delivery:
    """Tracks explicitly named deliverables and protects verified snapshots."""

    def __init__(self, session: Any, instruction: str, workdir: str) -> None:
        self.session = session
        self.workdir = workdir or session.workdir
        self.private = "/tmp/.harness/deliv-" + uuid4().hex[:12]
        self.targets = extract_target_paths(instruction, self.workdir)
        self.baseline: dict[str, Any] = {}
        self.rows: dict[str, Any] = {}
        self.snapshot: str | None = None
        self.snapshot_version: int | None = None
        self.hashes: list[str] | None = None
        self.best_members: int = 0
        self.version: int = 0
        self.first_target_file_turn: int | None = None
        self.first_valid_deliverable_turn: int | None = None
        self.restored: bool = False
        self._ready = False
        self._initialized = False

    async def _ensure_probe(self) -> None:
        if self._ready:
            return
        res = await self.session.exec("mkdir -p " + shlex.quote(self.private), timeout_sec=10)
        if res.get("exit_code") or res.get("timed_out"):
            raise RuntimeError("failed to create delivery probe directory")
        src = Path(__file__).with_name("delivery_probe.py").read_bytes()
        await self.session.write_file(self.private + "/delivery_probe.py", src)
        self._ready = True

    async def _run_probe(self, payload: dict[str, Any]) -> dict[str, Any]:
        await self._ensure_probe()
        cmd = shlex.join(
            ["python3", self.private + "/delivery_probe.py", json.dumps(payload, separators=(",", ":"))]
        )
        res = await self.session.exec(cmd, timeout_sec=45)
        out = (res.get("output") or "").strip()
        if res.get("exit_code") or res.get("timed_out") or not out:
            self._ready = False
            raise RuntimeError(f"delivery probe failed: {out[-200:]}")
        return json.loads(out.splitlines()[-1])

    async def observe(self, turn: int, *, force: bool = False) -> dict[str, Any]:
        if not self.targets:
            return {"state": "UNKNOWN", "targets": [], "errors": [], "warnings": [], "version": self.version}
        try:
            if not self._initialized:
                base = await self._run_probe(
                    {"root": self.workdir, "targets": self.targets, "baseline_only": True}
                )
                self.baseline = {k: v.get("signature") for k, v in (base.get("rows") or {}).items()}
                self._initialized = True
                if turn == 0:
                    return {
                        "state": "MISSING",
                        "targets": self.targets,
                        "errors": [],
                        "warnings": [],
                        "version": self.version,
                    }

            res = await self._run_probe(
                {
                    "root": self.workdir,
                    "targets": self.targets,
                    "baseline": self.baseline,
                    "previous": self.rows,
                    "snapshot": self.snapshot,
                    "hashes": self.hashes,
                    "best_members": self.best_members,
                    "harden": True,
                    "force": force,
                }
            )
        except Cancelled:
            raise
        except Exception as exc:
            return {
                "state": "UNKNOWN",
                "targets": self.targets,
                "errors": [f"probe_error:{type(exc).__name__}"],
                "warnings": [],
                "version": self.version,
            }

        new_rows = res.get("rows") or {}
        changed = any(
            new_rows.get(n, {}).get("signature") != self.rows.get(n, {}).get("signature")
            for n in self.targets
        )
        if changed:
            self.version += 1
        self.rows = new_rows
        if res.get("snapshot") and res.get("snapshot") != self.snapshot:
            self.snapshot = res["snapshot"]
            self.snapshot_version = self.version
            self.hashes = res.get("hashes")
            self.best_members = int(res.get("best_members") or self.best_members)

        state = str(res.get("state") or "UNKNOWN")
        if res.get("current") and self.first_target_file_turn is None and turn > 0:
            self.first_target_file_turn = turn
        if state == "VALID" and self.first_valid_deliverable_turn is None and turn > 0:
            self.first_valid_deliverable_turn = turn

        errors = [
            f"{name}: {row['error']}"
            for name, row in self.rows.items()
            if row.get("state") in {"INVALID", "MISSING"} and row.get("error")
        ]
        warnings = []
        if res.get("member_regression"):
            warnings.append(
                f"Member regression detected: current archive has fewer members than previous valid snapshot ({self.best_members})."
            )
        for name, row in self.rows.items():
            meta = row.get("meta") or {}
            for w in meta.get("warnings") or []:
                warnings.append(f"{name}: {w}")
            if meta.get("formula_errors"):
                warnings.append(f"{name}: Excel formula errors {meta['formula_errors'][:4]}")
            if meta.get("uncached_formulas"):
                warnings.append(f"{name}: {meta['uncached_formulas']} Excel formulas lack cached values")

        return {
            "state": state,
            "targets": self.targets,
            "current": res.get("current", []),
            "errors": errors,
            "warnings": warnings,
            "version": self.version,
            "first_target_file_turn": self.first_target_file_turn,
            "first_valid_deliverable_turn": self.first_valid_deliverable_turn,
            "member_regression": bool(res.get("member_regression")),
        }

    def manifest(self) -> dict[str, Any]:
        """Build a compact factual manifest of on-disk deliverables for the Clean-Slate Evaluator."""
        items = {}
        for name in self.targets:
            row = self.rows.get(name) or {}
            sig = row.get("signature")
            entry: dict[str, Any] = {
                "state": row.get("state", "UNKNOWN"),
                "bytes": sig[3] if sig else 0,
            }
            if row.get("error"):
                entry["error"] = row["error"]
            meta = row.get("meta") or {}
            if meta:
                entry["meta"] = meta
            items[name] = entry
        return items

    async def finalize(self) -> dict[str, Any]:
        """Restore the last verified non-regressed snapshot if current targets are broken/missing."""
        if not self.targets:
            return {
                "state": "UNKNOWN",
                "restored": False,
                "first_target_file_turn": self.first_target_file_turn,
                "first_valid_deliverable_turn": self.first_valid_deliverable_turn,
            }
        try:
            res = await self._run_probe(
                {
                    "root": self.workdir,
                    "targets": self.targets,
                    "baseline": self.baseline,
                    "previous": self.rows,
                    "snapshot": self.snapshot,
                    "hashes": self.hashes,
                    "best_members": self.best_members,
                    "harden": True,
                    "restore": True,
                    "force": True,
                }
            )
            self.rows = res.get("rows") or self.rows
            self.restored = bool(res.get("restored"))
            return {
                "state": str(res.get("state") or "UNKNOWN"),
                "restored": self.restored,
                "first_target_file_turn": self.first_target_file_turn,
                "first_valid_deliverable_turn": self.first_valid_deliverable_turn,
            }
        except Cancelled:
            raise
        except Exception:
            return {
                "state": "UNKNOWN",
                "restored": self.restored,
                "first_target_file_turn": self.first_target_file_turn,
                "first_valid_deliverable_turn": self.first_valid_deliverable_turn,
            }
