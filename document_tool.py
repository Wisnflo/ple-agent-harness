"""Task-side file operations for R32; invoked via TaskBridge.exec."""
from __future__ import annotations

import base64
import codecs
import fnmatch
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile


EXCEL_ERROR_TOKENS = {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!"}
IGNORED_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", ".mypy_cache"}
TEXT_GREP_EXTS = {
    ".py", ".txt", ".md", ".csv", ".tsv", ".json", ".geojson", ".yaml", ".yml",
    ".toml", ".ini", ".cfg", ".xml", ".svg", ".html", ".htm", ".sh", ".bash",
    ".js", ".ts", ".c", ".cpp", ".h", ".m", ".f", ".f90", ".inp", ".dat", ".log",
    ".rst", ".tex", ".sql", ".dxf",
}


def text_slice(path: Path, args: dict, soft: int) -> dict:
    size = path.stat().st_size
    start = min(size, max(0, int(args.get("start_byte", 0))))
    limit = max(4, min(int(args.get("max_bytes", soft)), soft // 2))
    numbered = bool(args.get("line_numbers", True))
    with path.open("rb") as f:
        if "start_line" in args or "end_line" in args:
            lo = max(1, int(args.get("start_line", 1)))
            hi = int(args.get("end_line", lo + 199))
            if hi < lo:
                raise ValueError("end_line precedes start_line")
            for _ in range(lo - 1):
                if not f.readline():
                    break
            start = f.tell()
            raw_lines = []
            consumed = 0
            for idx in range(lo, hi + 1):
                line = f.readline(max(1, limit - consumed))
                if not line:
                    break
                consumed += len(line)
                raw_lines.append((idx, line))
                if consumed >= limit:
                    break
            end = start + consumed
            if numbered:
                rendered = "".join(f"{idx}: {ln.decode('utf-8', 'replace')}" for idx, ln in raw_lines)
            else:
                rendered = b"".join(ln for _, ln in raw_lines).decode("utf-8", "replace")
            return dict(
                text=rendered,
                total_bytes=size,
                start_byte=start,
                start_line=lo,
                lines_returned=len(raw_lines),
                truncated=end < size,
                next_start_byte=end if end < size else None,
            )
        for _ in range(3):
            if not 0 < start < size:
                break
            f.seek(start)
            if f.read(1)[0] & 0xC0 != 0x80:
                break
            start -= 1
        f.seek(start)
        raw = f.read(limit)
    decoder = codecs.getincrementaldecoder("utf8")("replace")
    value = decoder.decode(raw, final=start + len(raw) >= size)
    end = start + len(raw) - len(decoder.getstate()[0])
    return dict(
        text=value,
        total_bytes=size,
        start_byte=start,
        truncated=end < size,
        next_start_byte=end if end < size else None,
    )


def edit(path: Path, args: dict) -> dict:
    text = path.read_bytes().decode("utf-8")
    old = args["old_text"]
    count = text.count(old)
    if not old or not count or (count > 1 and not args.get("replace_all")):
        raise ValueError(f"expected unique non-empty snippet, found {count} matches")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(text.replace(old, args["new_text"]).encode("utf-8"))
            f.close()
            temp.chmod(path.stat().st_mode)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    return {"replacements": count}


def coordinate(name: str) -> tuple[int, int]:
    m = re.fullmatch(r"\$?([A-Za-z]+)\$?([1-9]\d*)", name)
    if m is None:
        raise ValueError(f"invalid cell: {name}")
    col = 0
    for ch in m[1].upper():
        col = col * 26 + ord(ch) - 64
    return col, int(m[2])


def xlsx(z: zipfile.ZipFile, args: dict) -> dict:
    sheets = {
        s.get("name"): next(v for k, v in s.items() if k.endswith("}id"))
        for s in ET.fromstring(z.read("xl/workbook.xml")).iterfind(".//{*}sheet")
    }
    sheet = args.get("sheet") or next(iter(sheets))
    if sheet not in sheets:
        raise ValueError(f"available sheets: {list(sheets)}")
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    target = next(r.get("Target") for r in rels if r.get("Id") == sheets[sheet])
    file = os.path.normpath(os.path.join("xl", target)).lstrip("/")
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        shared = ["".join(s.itertext()) for s in ET.fromstring(z.read("xl/sharedStrings.xml"))]
    span = args.get("cell_range") or "A1:L40"
    start, _, end = span.partition(":")
    x, y = coordinate(start)
    x2, y2 = coordinate(end or start)
    if x > x2 or y > y2:
        raise ValueError("inverted cell range")
    cells, cols, rows = {}, 0, 0
    formula_errors = []
    with z.open(file) as f:
        for _, c in ET.iterparse(f):
            if not c.tag.endswith("}c") or not c.get("r"):
                continue
            ref = c.get("r")
            col, row = coordinate(ref)
            cols, rows = max(cols, col), max(rows, row)
            val, formula = c.findtext("{*}v"), c.findtext("{*}f")
            ctype = c.get("t")
            if ctype == "s" and val:
                val = shared[int(val)]
            elif ctype == "inlineStr":
                val = "".join(t.text or "" for t in c.iterfind(".//{*}t"))
            if ctype == "e" or (isinstance(val, str) and val.strip() in EXCEL_ERROR_TOKENS):
                if len(formula_errors) < 20:
                    formula_errors.append(f"{ref}={val}")
            if x <= col <= x2 and y <= row <= y2:
                if val is not None or formula is not None:
                    cells[ref] = {"formula": "=" + formula, "cached": val} if formula is not None else val
            c.clear()
    out = dict(
        sheets=list(sheets),
        sheet=sheet,
        cell_range=span,
        max_row=rows,
        max_col=cols,
        cells=cells,
    )
    if formula_errors:
        out["formula_errors"] = formula_errors
    return out


def page_list(spec, count: int) -> list[int]:
    if not spec:
        return list(range(1, min(count, 5) + 1))
    result = []
    for part in str(spec).split(","):
        lo, _, hi = part.partition("-")
        if not 1 <= int(lo) <= int(hi or lo) <= count:
            raise ValueError(f"expected page range within 1..{count}")
        result.extend(range(int(lo), int(hi or lo) + 1))
    return sorted(set(result))


def fitz_module():
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    return fitz


def pdf(path: Path, spec) -> dict:
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        count = len(reader.pages)
        read = lambda p: reader.pages[p - 1].extract_text()
    except ImportError:
        try:
            doc = fitz_module().open(str(path))
            count = len(doc)
            read = lambda p: doc[p - 1].get_text()
        except ImportError:
            info = subprocess.check_output(["pdfinfo", str(path)], text=True)
            count = int(re.search(r"Pages:\s+(\d+)", info)[1])
            read = lambda p: subprocess.check_output(
                ["pdftotext", "-f", str(p), "-l", str(p), str(path), "-"], text=True
            )
    return dict(
        page_count=count,
        pages={p: read(p) or "[no text; use render_page]" for p in page_list(spec, count)},
    )


def render(path: Path, args: dict, cap: int) -> dict:
    page = int(args.get("page", 1))
    dpi = max(72, min(300, int(args.get("dpi", 150))))
    x, y, u, v = map(float, args.get("crop") or [0, 0, 1, 1])
    if not (0 <= x < u <= 1 and 0 <= y < v <= 1 and page >= 1):
        raise ValueError("invalid page or normalized crop")
    limit = (min(cap - 2048, 88000) - 1024) * 3 // 4
    try:
        fitz = fitz_module()
    except ImportError:
        fitz = None
    if fitz and path.suffix.lower() == ".pdf":
        doc = fitz.open(str(path))
        pg = doc[page - 1]
        w, h = pg.rect.width, pg.rect.height
        clip = fitz.Rect(x * w, y * h, u * w, v * h)
        if "crop" in args and "dpi" not in args:
            dpi = min(300, dpi / min(u - x, v - y))
        scale = min(dpi / 72, 1400 / max(clip.width, clip.height))
        for _ in range(10):
            pix = pg.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, alpha=False)
            data, mime = pix.tobytes("png"), "png"
            if len(data) > limit:
                try:
                    data, mime = pix.tobytes("jpeg", jpg_quality=80), "jpeg"
                except (TypeError, ValueError):
                    pass
            if len(data) <= limit:
                break
            scale *= 0.8
        width, height = pix.width, pix.height
    else:
        from PIL import Image
        if path.suffix.lower() == ".pdf":
            data = subprocess.check_output(
                ["pdftoppm", "-singlefile", "-png", "-scale-to", "2800",
                 "-r", str(dpi), "-f", str(page), "-l", str(page), str(path)]
            )
            image = Image.open(io.BytesIO(data))
        else:
            image = Image.open(path)
            image.seek(page - 1)
        w, h = image.size
        image = image.crop((x * w, y * h, u * w, v * h)).convert("RGB")
        for i in range(10):
            side = int(1400 * (0.8 ** i))
            image.thumbnail((side, side))
            for mime in ("png", "jpeg"):
                buf = io.BytesIO()
                image.save(buf, format=mime, quality=80)
                data = buf.getvalue()
                if len(data) <= limit:
                    break
            if len(data) <= limit:
                break
        width, height = image.size
    if len(data) > limit:
        raise ValueError("render too large for transport; request a crop")
    return dict(
        page=page,
        width=width,
        height=height,
        crop=[x, y, u, v],
        image_url=f"data:image/{mime};base64," + base64.b64encode(data).decode(),
    )


def find_files(workdir: Path, args: dict) -> dict:
    base = Path(args.get("path") or workdir).resolve(strict=True)
    roots = [workdir.resolve(), Path("/tmp").resolve(), Path("/work").resolve()]
    if not any(base == r or r in base.parents for r in roots):
        raise ValueError("search path outside workspace or scratch")
    pattern = str(args.get("pattern") or "*")
    limit = max(1, min(200, int(args.get("limit", 120))))
    matches = []
    total = 0
    for cur, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
        cur_p = Path(cur)
        for fname in sorted(files):
            fp = cur_p / fname
            rel = fp.relative_to(base).as_posix()
            if fnmatch.fnmatch(fname.lower(), pattern.lower()) or fnmatch.fnmatch(rel.lower(), pattern.lower()):
                total += 1
                if len(matches) < limit:
                    try:
                        sz = fp.stat().st_size
                    except OSError:
                        sz = -1
                    matches.append({"path": rel, "bytes": sz})
    return {"base": str(base), "total": total, "truncated": total > limit, "files": matches}


def grep_files(workdir: Path, args: dict) -> dict:
    base = Path(args.get("path") or workdir).resolve(strict=True)
    roots = [workdir.resolve(), Path("/tmp").resolve(), Path("/work").resolve()]
    if not any(base == r or r in base.parents for r in roots):
        raise ValueError("grep path outside workspace or scratch")
    query = str(args.get("query") or "")
    if not query:
        raise ValueError("query must be non-empty")
    is_regex = bool(args.get("regex", False))
    flags = re.IGNORECASE if args.get("ignore_case", True) else 0
    rx = re.compile(query if is_regex else re.escape(query), flags)
    glob_pat = str(args.get("glob") or "*")
    limit = max(1, min(100, int(args.get("limit", 50))))
    hits = []
    scanned = 0
    files_iter = [base] if base.is_file() else None
    if files_iter is None:
        files_iter = []
        for cur, dirs, files in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
            for fname in sorted(files):
                fp = Path(cur) / fname
                if fp.suffix.lower() in TEXT_GREP_EXTS and fnmatch.fnmatch(fname.lower(), glob_pat.lower()):
                    files_iter.append(fp)
    for fp in files_iter:
        try:
            if fp.stat().st_size > 8 * 1024 * 1024:
                continue
            scanned += 1
            rel = fp.name if base.is_file() else fp.relative_to(base).as_posix()
            with fp.open("r", encoding="utf-8", errors="replace") as f:
                for lineno, line in enumerate(f, 1):
                    if rx.search(line):
                        hits.append({"path": rel, "line": lineno, "text": line.rstrip()[:240]})
                        if len(hits) >= limit:
                            return {"hits": hits, "truncated": True, "files_scanned": scanned}
        except OSError:
            continue
    return {"hits": hits, "truncated": False, "files_scanned": scanned}


def handle(request: dict) -> dict:
    args, action = request["args"], request["action"]
    workdir = Path(request["workdir"]).resolve()
    if action == "workspace_map":
        return find_files(workdir, {"path": str(workdir), "pattern": "*", "limit": int(args.get("limit", 120))})
    if action == "find_files":
        return find_files(workdir, args)
    if action == "grep_files":
        return grep_files(workdir, args)

    path = Path(args["path"]).resolve(strict=True)
    roots = [workdir, Path("/tmp").resolve(), Path("/work").resolve()]
    if not any(root in path.parents for root in roots):
        raise ValueError("path resolves outside workspace or scratch")
    private = Path(__file__).resolve().parent
    if private in path.parents and action != "read_file":
        raise ValueError("protected scratch path")
    ext = path.suffix.lower()
    if action == "edit_file":
        return edit(path, args)
    if action == "render_page":
        return render(path, args, request["cap"])
    if "start_byte" in args or "max_bytes" in args:
        return text_slice(path, args, request["soft"])
    if ext == ".pdf":
        return pdf(path, args.get("pages"))
    if ext in {".xlsx", ".xlsm", ".docx", ".zip"}:
        with zipfile.ZipFile(path) as z:
            if ext == ".zip":
                return {"members": [{"name": i.filename, "bytes": i.file_size} for i in z.infolist() if not i.is_dir()]}
            if ext == ".docx":
                doc = ET.fromstring(z.read("word/document.xml"))
                lines = ["".join(t.text or "" for t in p.iterfind(".//{*}t"))
                         for p in doc.iterfind(".//{*}p")]
                start = max(1, int(args.get("start_line", 1)))
                end = int(args.get("end_line", start + 199))
                return dict(text="\n".join(lines[start - 1:end]), paragraphs=len(lines))
            return xlsx(z, args)
    return text_slice(path, args, request["soft"])


def main() -> None:
    try:
        request = json.loads(sys.argv[1])
        result = {"ok": True, "path": request["args"].get("path", request["workdir"]), **handle(request)}
        output = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        if len(output.encode()) > request["cap"] - 512:
            with tempfile.NamedTemporaryFile(
                dir=Path(__file__).parent, suffix=".txt", mode="w", encoding="utf8", delete=False
            ) as f:
                f.write(output)
            output = json.dumps(
                dict(
                    ok=True,
                    raw_path=f.name,
                    truncated=True,
                    preview=output[: min(1000, request["cap"] // 16)],
                )
            )
        print(output)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"[:600]}))


if __name__ == "__main__":
    main()
