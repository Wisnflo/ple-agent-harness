"""Clean ACI toolset, direct MCP routing, and safe task-side execution for PLE."""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import posixpath
import re
import shlex
from typing import Any
from uuid import uuid4

from taskbridge import Cancelled, TaskError


READ_ONLY_TOOLS = frozenset(
    {"read_file", "find_files", "grep_files", "render_page", "mcp_list_tools"}
)
MUTATING_TOOLS = frozenset({"exec", "write_file", "edit_file"})

MASKED_TRACEBACK_RE = re.compile(
    r"(?:Traceback \(most recent call last\):|^\s*(?:SyntaxError|IndentationError|ModuleNotFoundError|ImportError|NameError|ZeroDivisionError):)",
    re.MULTILINE,
)


def _norm_path(raw: str, workdir: str) -> str:
    if not raw:
        return workdir
    p = raw.strip()
    if not p.startswith("/"):
        p = posixpath.join(workdir, p)
    return posixpath.normpath(p)


def _compact_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


class ToolBox:
    """Manages core ACI tools + direct/fallback MCP tool schemas and execution."""

    def __init__(self, session: Any, workdir: str) -> None:
        self.session = session
        self.workdir = workdir or session.workdir
        self.private = "/tmp/.harness/doc-" + uuid4().hex[:12]
        self.soft_bytes = int(os.getenv("A1_TOOL_OUTPUT_SOFT_BYTES", "16384"))
        self.vision_enabled = os.getenv("MODEL_VISION", "1") == "1"
        self.direct_mcp_limit = int(os.getenv("PLE_DIRECT_MCP_LIMIT", "25"))
        self._doc_ready = False
        self._doc_lock: asyncio.Lock | None = None
        self.mcp_tools: list[dict[str, Any]] = []
        self.direct_mcp_map: dict[str, tuple[str, str]] = {}
        self.mcp_mode: str = "none"  # "none" | "direct" | "fallback"
        self.schemas: list[dict[str, Any]] = []

    async def initialize(self) -> None:
        """Discover MCP tools once and lock the static tool schema list (KV-cache friendly)."""
        await self._discover_mcp()
        self.schemas = self._build_schemas()

    async def _discover_mcp(self) -> None:
        discovered: list[dict[str, Any]] = []
        self._mcp_clients: dict[str, Any] = {}

        # Path 1: Real PLE TaskBridge session.mcp_servers via taskbridge.MCPClient
        servers = getattr(self.session, "mcp_servers", None)
        if isinstance(servers, list) and servers:
            try:
                from taskbridge import MCPClient
            except Exception:
                MCPClient = None
            if MCPClient is not None:
                for srv in servers:
                    if not isinstance(srv, dict):
                        continue
                    sname = str(srv.get("name") or "default")
                    surl = str(srv.get("url") or "")
                    if not surl:
                        continue
                    try:
                        mc = MCPClient(self.session, surl, client="ple-harness")
                        await mc.initialize()
                        tools = await mc.list_tools()
                        self._mcp_clients[sname] = mc
                        for item in tools:
                            if isinstance(item, dict) and item.get("name"):
                                entry = dict(item)
                                entry["server"] = sname
                                discovered.append(entry)
                    except Cancelled:
                        raise
                    except Exception:
                        continue

        # Path 2: Duck-typed session.mcp_list_tools (offline mock / custom bridge)
        if not discovered:
            list_fn = getattr(self.session, "mcp_list_tools", None)
            if callable(list_fn):
                try:
                    raw = await list_fn()
                except Cancelled:
                    raise
                except Exception:
                    raw = None
                if isinstance(raw, list):
                    for item in raw:
                        if isinstance(item, dict) and item.get("name"):
                            discovered.append(item)
                elif isinstance(raw, dict):
                    for server, tools in raw.items():
                        if isinstance(tools, list):
                            for item in tools:
                                if isinstance(item, dict) and item.get("name"):
                                    entry = dict(item)
                                    entry.setdefault("server", str(server))
                                    discovered.append(entry)

        self.mcp_tools = discovered
        if not discovered:
            self.mcp_mode = "none"
            return

        if len(discovered) <= self.direct_mcp_limit:
            self.mcp_mode = "direct"
            self.direct_mcp_map.clear()
            used_names = {
                "exec", "read_file", "write_file", "edit_file",
                "find_files", "grep_files", "render_page",
            }
            for item in discovered:
                server = str(item.get("server") or "default")
                orig_name = str(item["name"])
                safe = re.sub(r"[^A-Za-z0-9_-]+", "_", f"mcp_{server}_{orig_name}")[:60]
                while safe in used_names:
                    safe = safe[:56] + "_" + uuid4().hex[:3]
                used_names.add(safe)
                self.direct_mcp_map[safe] = (server, orig_name)
                item["_exposed_name"] = safe
        else:
            self.mcp_mode = "fallback"

    def _build_schemas(self, *, read_only: bool = False) -> list[dict[str, Any]]:
        schemas: list[dict[str, Any]] = [
            {
                "type": "function",
                "function": {
                    "name": "exec",
                    "description": (
                        "Run a bash command inside the task container (default cwd is the task workspace). "
                        "Use for Python/solver execution, CAD/spreadsheet verification, unit tests, and packaging."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "command": {"type": "string", "description": "Shell command to execute."},
                            "timeout_sec": {
                                "type": "integer",
                                "description": "Optional timeout in seconds (default 180, max 600).",
                            },
                        },
                        "required": ["command"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "read_file",
                    "description": (
                        "Read a text/code file (with line numbers), PDF pages, DOCX paragraphs, "
                        "XLSX cell range (with formula error detection), or ZIP member listing."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "Path relative to workspace or absolute."},
                            "start_line": {"type": "integer", "description": "1-based start line for text/DOCX."},
                            "end_line": {"type": "integer", "description": "1-based end line for text/DOCX."},
                            "start_byte": {"type": "integer", "description": "Optional byte offset for large text."},
                            "max_bytes": {"type": "integer", "description": "Optional byte cap."},
                            "pages": {"type": "string", "description": "PDF page spec, e.g. '1-5' or '1,3,7'."},
                            "sheet": {"type": "string", "description": "XLSX worksheet name."},
                            "cell_range": {"type": "string", "description": "XLSX range, e.g. 'A1:L40'."},
                        },
                        "required": ["path"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "find_files",
                    "description": "Recursively list files matching a glob pattern inside workspace or /tmp.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "Base directory (default workspace)."},
                            "pattern": {"type": "string", "description": "Glob pattern, e.g. '*.pdf' or '*spec*'."},
                            "limit": {"type": "integer", "description": "Max files to return (default 120)."},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "grep_files",
                    "description": "Search text/code/CSV/DXF/MD files for a keyword or regex.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Search term or regex."},
                            "path": {"type": "string", "description": "Directory or file (default workspace)."},
                            "glob": {"type": "string", "description": "Filename glob filter, e.g. '*.py'."},
                            "regex": {"type": "boolean", "description": "Treat query as regex (default false)."},
                            "limit": {"type": "integer", "description": "Max hits (default 50)."},
                        },
                        "required": ["query"],
                    },
                },
            },
        ]

        if not read_only:
            schemas.extend(
                [
                    {
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "description": "Create or overwrite a UTF-8 text/code file in the workspace or /tmp.",
                            "parameters": {
                                "type": "object",
                                "properties": {
                                    "path": {"type": "string", "description": "Destination path."},
                                    "content": {"type": "string", "description": "Complete file contents."},
                                },
                                "required": ["path", "content"],
                            },
                        },
                    },
                    {
                        "type": "function",
                        "function": {
                            "name": "edit_file",
                            "description": "Replace an exact unique text snippet in an existing UTF-8 file.",
                            "parameters": {
                                "type": "object",
                                "properties": {
                                    "path": {"type": "string", "description": "Path to file."},
                                    "old_text": {"type": "string", "description": "Exact snippet to replace."},
                                    "new_text": {"type": "string", "description": "Replacement text."},
                                    "replace_all": {"type": "boolean", "description": "Replace all occurrences."},
                                },
                                "required": ["path", "old_text", "new_text"],
                            },
                        },
                    },
                ]
            )

        if self.vision_enabled:
            schemas.append(
                {
                    "type": "function",
                    "function": {
                        "name": "render_page",
                        "description": (
                            "Render a PDF page or image (with optional normalized [x0,y0,x1,y1] crop) "
                            "to visually inspect engineering drawings, tables, plots, or rendered outputs."
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "path": {"type": "string", "description": "Path to PDF or image."},
                                "page": {"type": "integer", "description": "1-based page number (default 1)."},
                                "dpi": {"type": "integer", "description": "DPI 72-300 (default 150)."},
                                "crop": {
                                    "type": "array",
                                    "items": {"type": "number"},
                                    "description": "Optional normalized [x0, y0, x1, y1] in [0, 1].",
                                },
                            },
                            "required": ["path"],
                        },
                    },
                }
            )

        if not read_only:
            if self.mcp_mode == "direct":
                for item in self.mcp_tools:
                    exposed = item.get("_exposed_name")
                    if not exposed:
                        continue
                    params = item.get("inputSchema") or item.get("parameters") or {
                        "type": "object",
                        "properties": {},
                    }
                    schemas.append(
                        {
                            "type": "function",
                            "function": {
                                "name": exposed,
                                "description": (
                                    f"[MCP {item.get('server', 'default')}] "
                                    f"{str(item.get('description') or item['name'])[:400]}"
                                ),
                                "parameters": params,
                            },
                        }
                    )
            elif self.mcp_mode == "fallback":
                schemas.extend(
                    [
                        {
                            "type": "function",
                            "function": {
                                "name": "mcp_list_tools",
                                "description": "List available MCP tools by optional keyword filter.",
                                "parameters": {
                                    "type": "object",
                                    "properties": {
                                        "query": {"type": "string", "description": "Optional substring filter."},
                                    },
                                },
                            },
                        },
                        {
                            "type": "function",
                            "function": {
                                "name": "mcp_call",
                                "description": "Invoke an MCP tool by server and tool name.",
                                "parameters": {
                                    "type": "object",
                                    "properties": {
                                        "server": {"type": "string"},
                                        "name": {"type": "string"},
                                        "arguments": {"type": "object"},
                                    },
                                    "required": ["name"],
                                },
                            },
                        },
                    ]
                )

        return schemas

    def evaluator_schemas(self) -> list[dict[str, Any]]:
        """Read-only + exec verification schema list for the Clean-Slate Evaluator."""
        return self._build_schemas(read_only=True)

    def is_read_only(self, name: str) -> bool:
        return name in READ_ONLY_TOOLS

    def is_mutating(self, name: str) -> bool:
        return name in MUTATING_TOOLS or name in self.direct_mcp_map or name == "mcp_call"

    async def _ensure_doc_helper(self) -> None:
        if self._doc_ready:
            return
        if self._doc_lock is None:
            self._doc_lock = asyncio.Lock()
        async with self._doc_lock:
            if self._doc_ready:
                return
            res = await self.session.exec("mkdir -p " + shlex.quote(self.private), timeout_sec=10)
            if res.get("exit_code") or res.get("timed_out"):
                raise RuntimeError("failed to create document helper directory")
            src = Path(__file__).with_name("document_tool.py").read_bytes()
            await self.session.write_file(self.private + "/document_tool.py", src)
            self._doc_ready = True

    async def _run_doc(self, action: str, args: dict[str, Any], *, timeout_sec: int = 60) -> dict[str, Any]:
        await self._ensure_doc_helper()
        cap = int(getattr(self.session, "max_output_bytes", 96000) or 96000)
        req = {
            "action": action,
            "args": args,
            "workdir": self.workdir,
            "soft": self.soft_bytes,
            "cap": cap,
        }
        cmd = shlex.join(["python3", self.private + "/document_tool.py", _compact_json(req)])
        res = await self.session.exec(cmd, timeout_sec=timeout_sec)
        out = (res.get("output") or "").strip()
        if res.get("timed_out"):
            return {"ok": False, "error": f"{action} timed out after {timeout_sec}s"}
        if not out:
            return {"ok": False, "error": f"{action} returned empty output (exit={res.get('exit_code')})"}
        try:
            return json.loads(out.splitlines()[-1])
        except json.JSONDecodeError:
            return {"ok": False, "error": f"malformed helper output: {out[-300:]}"}

    async def workspace_map(self, limit: int = 100) -> str:
        """Build a compact Turn-0 file inventory of the task workspace."""
        try:
            res = await self._run_doc("workspace_map", {"limit": limit}, timeout_sec=30)
            if not res.get("ok"):
                return f"[workspace_map unavailable: {res.get('error')}]"
            files = res.get("files") or []
            total = int(res.get("total") or len(files))
            lines = [f"Workspace: {self.workdir} ({total} files)"]
            for f in files[:limit]:
                lines.append(f"  - {f['path']} ({f['bytes']} B)")
            if res.get("truncated"):
                lines.append(f"  ... ({total - len(files)} more files; use find_files/grep_files)")
            return "\n".join(lines)
        except Cancelled:
            raise
        except Exception as exc:
            return f"[workspace_map error: {type(exc).__name__}]"

    def _truncate_text(self, text: str) -> str:
        raw = text.encode("utf-8", "replace")
        if len(raw) <= self.soft_bytes:
            return text
        head_n = self.soft_bytes * 2 // 3
        tail_n = self.soft_bytes - head_n - 120
        head = raw[:head_n].decode("utf-8", "ignore")
        tail = raw[-max(256, tail_n):].decode("utf-8", "ignore")
        omitted = len(raw) - len(head.encode("utf-8")) - len(tail.encode("utf-8"))
        return f"{head}\n\n[... {omitted} bytes omitted ...]\n\n{tail}"

    async def run(self, name: str, raw_args: str | dict[str, Any]) -> tuple[str, dict[str, Any] | None, bool]:
        """Execute a single tool call. Returns (tool_content, optional_image_event, is_error)."""
        if isinstance(raw_args, str):
            try:
                args = json.loads(raw_args) if raw_args.strip() else {}
            except json.JSONDecodeError as exc:
                return _compact_json({"ok": False, "error": f"invalid JSON arguments: {exc}"}), None, True
        elif isinstance(raw_args, dict):
            args = dict(raw_args)
        else:
            return _compact_json({"ok": False, "error": "arguments must be a JSON object"}), None, True

        try:
            if name == "exec":
                return await self._exec(args)
            if name == "write_file":
                return await self._write_file(args)
            if name == "read_file":
                p = _norm_path(str(args.get("path") or ""), self.workdir)
                args["path"] = p
                res = await self._run_doc("read_file", args, timeout_sec=60)
                return self._truncate_text(_compact_json(res)), None, not bool(res.get("ok"))
            if name == "edit_file":
                p = _norm_path(str(args.get("path") or ""), self.workdir)
                args["path"] = p
                res = await self._run_doc("edit_file", args, timeout_sec=30)
                return _compact_json(res), None, not bool(res.get("ok"))
            if name == "find_files":
                if args.get("path"):
                    args["path"] = _norm_path(str(args["path"]), self.workdir)
                res = await self._run_doc("find_files", args, timeout_sec=30)
                return self._truncate_text(_compact_json(res)), None, not bool(res.get("ok"))
            if name == "grep_files":
                if args.get("path"):
                    args["path"] = _norm_path(str(args["path"]), self.workdir)
                res = await self._run_doc("grep_files", args, timeout_sec=45)
                return self._truncate_text(_compact_json(res)), None, not bool(res.get("ok"))
            if name == "render_page":
                if not self.vision_enabled:
                    return _compact_json({"ok": False, "error": "vision is disabled"}), None, True
                p = _norm_path(str(args.get("path") or ""), self.workdir)
                args["path"] = p
                res = await self._run_doc("render_page", args, timeout_sec=60)
                if not res.get("ok") or not res.get("image_url"):
                    return _compact_json(res), None, True
                img_url = str(res.pop("image_url"))
                label = f"{posixpath.basename(p)} p{res.get('page', 1)} crop={res.get('crop')}"
                img_event = {"label": label, "image_url": img_url}
                return _compact_json(res), img_event, False
            if name == "mcp_list_tools":
                q = str(args.get("query") or "").lower()
                matches = [
                    {
                        "server": t.get("server", "default"),
                        "name": t["name"],
                        "description": str(t.get("description") or "")[:200],
                    }
                    for t in self.mcp_tools
                    if not q or q in str(t["name"]).lower() or q in str(t.get("description") or "").lower()
                ]
                return self._truncate_text(_compact_json({"ok": True, "tools": matches[:50]})), None, False
            if name == "mcp_call":
                return await self._mcp_call(
                    str(args.get("server") or ""),
                    str(args.get("name") or ""),
                    args.get("arguments") or {},
                )
            if name in self.direct_mcp_map:
                server, orig_name = self.direct_mcp_map[name]
                return await self._mcp_call(server, orig_name, args)
            return _compact_json({"ok": False, "error": f"unknown tool: {name}"}), None, True
        except Cancelled:
            raise
        except TaskError as exc:
            return _compact_json({"ok": False, "error": f"TaskError: {exc}"}), None, True
        except Exception as exc:
            return _compact_json({"ok": False, "error": f"{type(exc).__name__}: {exc}"[:400]}), None, True

    async def _exec(self, args: dict[str, Any]) -> tuple[str, None, bool]:
        command = str(args.get("command") or "")
        if not command.strip():
            return _compact_json({"ok": False, "error": "empty command"}), None, True
        timeout = max(5, min(600, int(args.get("timeout_sec") or 180)))
        res = await self.session.exec(command, timeout_sec=timeout)
        exit_code = int(res.get("exit_code") or 0)
        timed_out = bool(res.get("timed_out"))
        output = str(res.get("output") or "")
        truncated_out = self._truncate_text(output)
        warnings: list[str] = []
        if exit_code == 0 and not timed_out and MASKED_TRACEBACK_RE.search(output):
            warnings.append(
                "Command exited 0 but output contains a Python traceback/error; verify script actually succeeded."
            )
        payload: dict[str, Any] = {
            "ok": (exit_code == 0 and not timed_out),
            "exit_code": exit_code,
            "timed_out": timed_out,
            "output": truncated_out,
        }
        if warnings:
            payload["warnings"] = warnings
        return _compact_json(payload), None, (exit_code != 0 or timed_out)

    async def _write_file(self, args: dict[str, Any]) -> tuple[str, None, bool]:
        path = _norm_path(str(args.get("path") or ""), self.workdir)
        content = args.get("content")
        if content is None:
            return _compact_json({"ok": False, "error": "missing content"}), None, True
        data = str(content).encode("utf-8")
        await self.session.write_file(path, data)
        return _compact_json({"ok": True, "path": path, "bytes": len(data)}), None, False

    async def _mcp_call(self, server: str, name: str, arguments: dict[str, Any]) -> tuple[str, None, bool]:
        if not name:
            return _compact_json({"ok": False, "error": "missing MCP tool name"}), None, True
        mc = getattr(self, "_mcp_clients", {}).get(server)
        if mc is None and not server and len(getattr(self, "_mcp_clients", {})) == 1:
            mc = next(iter(self._mcp_clients.values()))
        if mc is not None:
            res = await mc.call_tool(name, arguments)
            text = res if isinstance(res, str) else _compact_json(res)
            return self._truncate_text(text), None, False
        call_fn = getattr(self.session, "mcp_call", None)
        if not callable(call_fn):
            return _compact_json({"ok": False, "error": "MCP unavailable in this session"}), None, True
        try:
            res = await call_fn(name, arguments, server=server) if server else await call_fn(name, arguments)
        except TypeError:
            res = await call_fn(name, arguments)
        text = res if isinstance(res, str) else _compact_json(res)
        return self._truncate_text(text), None, False
