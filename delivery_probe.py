"""Task-container side structural checks, Excel formula-error scan, manifest & snapshot I/O."""
from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import shutil
import stat
import subprocess
import sys
from tempfile import NamedTemporaryFile, mkdtemp
from xml.etree import ElementTree as ET
import zipfile


MAX_PARSE_BYTES = 128 * 1024 * 1024
MAX_SNAPSHOT_BYTES = 256 * 1024 * 1024
MAX_XML_BYTES = 24 * 1024 * 1024
SCRIPT_EXTS = {".py", ".pyc", ".sh", ".bash", ".js", ".ts", ".log", ".tmp", ".swp"}
EXCEL_ERRORS = {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!"}
MEMBER_FORMATS = {
    ".xlsx", ".docx", ".pptx", ".json", ".geojson", ".dxf", ".pdf",
    ".xml", ".svg", ".csv", ".tsv",
}


def _xml(archive: zipfile.ZipFile, name: str) -> ET.Element:
    if archive.getinfo(name).file_size > MAX_XML_BYTES:
        raise NotImplementedError("XML part exceeds validation limit")
    return ET.fromstring(archive.read(name))


def _scan_xlsx_details(archive: zipfile.ZipFile) -> dict:
    """Validate workbook XML and report sheet names, formula errors, and uncached formulas."""
    root = _xml(archive, "xl/workbook.xml")
    sheets = [node for node in root.iter() if node.tag.rsplit("}", 1)[-1] == "sheet"]
    if not sheets:
        raise ValueError("workbook has no sheet declarations")
    rels = {e.get("Id"): e for e in _xml(archive, "xl/_rels/workbook.xml.rels")}
    sheet_names = []
    formula_errors = []
    uncached_formulas = 0
    for sheet in sheets:
        sname = sheet.get("name") or ""
        sheet_names.append(sname)
        rel_id = next((v for k, v in sheet.attrib.items() if k.endswith("}id")), None)
        relation = rels.get(rel_id)
        if relation is None or relation.get("TargetMode") == "External":
            raise ValueError("unresolved workbook sheet relationship")
        target = relation.get("Target") or ""
        part = posixpath.normpath(target.lstrip("/") if target.startswith("/") else "xl/" + target)
        if not part.startswith("xl/"):
            raise ValueError("invalid workbook sheet relationship")
        ws = _xml(archive, part)
        for c in ws.iter():
            if not c.tag.endswith("}c"):
                continue
            ref = c.get("r") or "?"
            ctype = c.get("t")
            v = c.findtext("{*}v")
            f = c.findtext("{*}f")
            if ctype == "e" or (isinstance(v, str) and v.strip() in EXCEL_ERRORS):
                if len(formula_errors) < 12:
                    formula_errors.append(f"{sname}!{ref}={v}")
            if f is not None and (v is None or v == ""):
                uncached_formulas += 1
    return {
        "sheets": sheet_names,
        "formula_errors": formula_errors,
        "uncached_formulas": uncached_formulas,
    }


def _office(archive: zipfile.ZipFile, suffix: str) -> dict:
    content = _xml(archive, "[Content_Types].xml")
    relations = _xml(archive, "_rels/.rels")
    main, expected_root = {
        ".xlsx": ("xl/workbook.xml", "workbook"),
        ".docx": ("word/document.xml", "document"),
        ".pptx": ("ppt/presentation.xml", "presentation"),
    }[suffix]
    expected_ns = {
        ".xlsx": "spreadsheetml",
        ".docx": "wordprocessingml",
        ".pptx": "presentationml",
    }[suffix]
    main_type = {
        ".xlsx": "spreadsheetml.sheet.main+xml",
        ".docx": "wordprocessingml.document.main+xml",
        ".pptx": "presentationml.presentation.main+xml",
    }[suffix]
    if not any(
        e.get("PartName") == "/" + main and (e.get("ContentType") or "").endswith(main_type)
        for e in content
    ) or not any(
        (e.get("Type") or "").endswith("/officeDocument")
        and (e.get("Target") or "").lstrip("/") == main
        and e.get("TargetMode") != "External"
        for e in relations
    ):
        raise ValueError("missing Office main-part declaration or relationship")
    root = _xml(archive, main)
    if root.tag not in {
        f"{{http://schemas.openxmlformats.org/{expected_ns}/2006/main}}{expected_root}",
        f"{{http://purl.oclc.org/ooxml/{expected_ns}/main}}{expected_root}",
    }:
        raise ValueError("unexpected Office main-part XML root")
    if suffix == ".xlsx":
        return _scan_xlsx_details(archive)
    if suffix == ".docx" and not any(x.tag.rsplit("}", 1)[-1] == "body" for x in root):
        raise ValueError("document body missing")
    return {}


def _pdf(path: Path) -> dict:
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            fitz = None
    if fitz is not None and hasattr(fitz, "open"):
        with fitz.open(str(path)) as doc:
            if not doc.is_pdf or doc.needs_pass or doc.page_count < 1:
                raise ValueError("PDF cannot be read as a nonempty document")
            doc.load_page(0)
            return {"pages": doc.page_count}
    try:
        from pypdf import PdfReader
    except ImportError:
        if not shutil.which("pdfinfo"):
            raise NotImplementedError("PDF parser unavailable") from None
        completed = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, timeout=4)
        if completed.returncode:
            raise ValueError("pdfinfo could not read PDF")
        return {}
    reader = PdfReader(str(path))
    if reader.is_encrypted or not len(reader.pages):
        raise ValueError("PDF cannot be read as a nonempty document")
    _ = reader.pages[0]
    return {"pages": len(reader.pages)}


def _reject_non_json(value: str) -> None:
    raise ValueError(f"non-JSON constant {value}")


def _members(archive: zipfile.ZipFile, entries: list[zipfile.ZipInfo]) -> tuple[str, str, dict]:
    """Parse supported ZIP members in isolation and build a member manifest."""
    unknown = ""
    manifest_members = []
    warnings = []
    for entry in entries:
        suffix = PurePosixPath(entry.filename).suffix.lower()
        info: dict = {"name": entry.filename, "bytes": entry.file_size}
        if suffix in MEMBER_FORMATS:
            with NamedTemporaryFile(suffix=suffix) as handle:
                with archive.open(entry) as stream:
                    shutil.copyfileobj(stream, handle)
                handle.flush()
                state, error, meta = check_format(Path(handle.name), harden=True)
            if meta:
                info.update(meta)
            if meta.get("formula_errors"):
                warnings.append(f"{entry.filename}: Excel errors {meta['formula_errors'][:4]}")
            if meta.get("uncached_formulas"):
                warnings.append(f"{entry.filename}: {meta['uncached_formulas']} uncached formulas")
            if state == "INVALID":
                detail = f"ZIP member {entry.filename[:140]!r}: {error}"
                return state, detail, {"members": manifest_members, "warnings": warnings}
            if state == "UNKNOWN" and "unavailable" not in error.lower():
                unknown = unknown or f"ZIP member {entry.filename[:140]!r}: {error}"
        manifest_members.append(info)
    meta_out = {"members": manifest_members, "member_count": len(entries)}
    if warnings:
        meta_out["warnings"] = warnings
    return ("UNKNOWN", unknown, meta_out) if unknown else ("VALID", "", meta_out)


def check_format(path: Path, *, harden: bool = True) -> tuple[str, str, dict]:
    suffix = path.suffix.lower()
    meta: dict = {}
    try:
        size = path.stat().st_size
        if size == 0:
            return "INVALID", "empty file", meta
        if size > MAX_PARSE_BYTES:
            return "UNKNOWN", "file exceeds validation limit", meta
        if suffix in {".zip", ".xlsx", ".docx", ".pptx"}:
            with zipfile.ZipFile(path) as archive:
                entries = [i for i in archive.infolist() if not i.is_dir()]
                if not entries or not any(i.file_size for i in entries):
                    return "INVALID", "archive has no nonempty member", meta
                if len(entries) > 4096 or sum(i.file_size for i in entries) > MAX_PARSE_BYTES:
                    return "UNKNOWN", "archive exceeds validation limit", meta
                if any(i.flag_bits & 1 for i in entries):
                    return "UNKNOWN", "encrypted archive", meta
                try:
                    bad = archive.testzip()
                except NotImplementedError:
                    return "UNKNOWN", "unsupported archive compression", meta
                if bad is not None:
                    return "INVALID", "archive CRC mismatch", meta
                if suffix != ".zip":
                    meta = _office(archive, suffix)
                elif all(PurePosixPath(i.filename).suffix.lower() in SCRIPT_EXTS for i in entries):
                    return "UNKNOWN", "archive contains only auxiliary-looking files", meta
                elif harden:
                    return _members(archive, entries)
        elif suffix in {".tgz", ".gz"}:
            import tarfile
            with tarfile.open(path, "r:gz") as archive:
                count, total_sz = 0, 0
                for item in archive:
                    if not item.isfile():
                        continue
                    count += 1
                    total_sz += item.size
                    if count > 4096 or total_sz > MAX_PARSE_BYTES:
                        return "UNKNOWN", "archive exceeds validation limit", meta
                    content = archive.extractfile(item)
                    if content is not None:
                        with content:
                            while content.read(65536):
                                pass
                if not count or not total_sz:
                    return "INVALID", "archive has no nonempty member", meta
        elif suffix == ".dxf":
            try:
                import ezdxf
            except ImportError:
                return "UNKNOWN", "DXF parser unavailable", meta
            document = ezdxf.readfile(str(path))
            _ = document.modelspace()
        elif suffix == ".pdf":
            meta = _pdf(path)
        elif suffix in {".json", ".geojson"}:
            json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=_reject_non_json)
        elif suffix in {".xml", ".svg"}:
            ET.parse(path)
        elif harden and suffix in {".csv", ".tsv"}:
            with path.open(encoding="utf-8-sig", newline="") as handle:
                try:
                    nonblank = False
                    for row in csv.reader(handle, delimiter="," if suffix == ".csv" else "\t", strict=True):
                        nonblank |= bool(row) and (len(row) > 1 or bool(row[0].strip()))
                    if not nonblank:
                        return "INVALID", "whitespace-only text", meta
                except UnicodeDecodeError:
                    return "UNKNOWN", "unrecognized text encoding", meta
                except csv.Error as exc:
                    if "field larger" in str(exc):
                        return "UNKNOWN", "CSV field exceeds parser limit", meta
                    raise
        elif suffix in {".txt", ".md", ".csv", ".tsv"}:
            with path.open(encoding="utf-8-sig") as handle:
                if not any(line.strip() for line in handle):
                    return "INVALID", "whitespace-only text", meta
        else:
            return "UNKNOWN", "no structural check for file format", meta
        return "VALID", "", meta
    except (NotImplementedError, PermissionError, subprocess.TimeoutExpired) as exc:
        return "UNKNOWN", type(exc).__name__, meta
    except Exception as exc:
        if harden and isinstance(exc, OSError) and exc.errno is not None:
            return "UNKNOWN", type(exc).__name__, meta
        return "INVALID", f"could not parse {suffix or 'file'} ({type(exc).__name__})", meta


def safe_target(root: Path, name: str) -> Path:
    candidate = root / name
    rel = PurePosixPath(name)
    if rel.is_absolute() or ".." in rel.parts or not rel.parts:
        raise ValueError("target outside task root")
    cursor = root
    for part in rel.parts:
        cursor /= part
        if cursor.is_symlink():
            raise ValueError("symlink target or ancestor")
    candidate.resolve().relative_to(root)
    return candidate


def fingerprint(path: Path):
    try:
        info = path.lstat()
        return [info.st_mode, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]
    except FileNotFoundError:
        return None


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        return digest.hexdigest()


def _richness_score(rows: dict, targets: list[str]) -> tuple[int, int]:
    """Count total archive members (or 1 per non-zip file) and total bytes for regression guard."""
    members = 0
    total_bytes = 0
    for name in targets:
        row = rows.get(name) or {}
        sig = row.get("signature")
        if sig:
            total_bytes += int(sig[3])
        meta = row.get("meta") or {}
        members += int(meta.get("member_count") or (1 if sig else 0))
    return members, total_bytes


def probe(root: Path, private: Path, request: dict) -> dict:
    rows = {}
    targets = request["targets"]
    previous = request.get("previous", {})
    baseline = request.get("baseline", {})
    harden = bool(request.get("harden", True))

    for name in targets:
        try:
            path = safe_target(root, name)
            signature = fingerprint(path)
            if request.get("baseline_only"):
                rows[name] = {"signature": signature}
                continue
            if signature is None or (signature == baseline.get(name) and signature is not None):
                state, error, meta = "MISSING", "no new candidate at the requested path", {}
            elif not stat.S_ISREG(signature[0]):
                state, error, meta = "INVALID", "target is not a regular file", {}
            elif not request.get("force") and signature == previous.get(name, {}).get("signature"):
                rows[name] = previous[name]
                continue
            else:
                state, error, meta = check_format(path, harden=harden)
            rows[name] = {"signature": signature, "state": state, "error": error, "meta": meta}
        except (OSError, ValueError):
            rows[name] = {"signature": None, "state": "UNKNOWN", "error": "cannot safely inspect path", "meta": {}}

    if request.get("baseline_only") or not targets:
        return {"rows": rows}

    states = {row["state"] for row in rows.values()}
    state = next((s for s in ("INVALID", "MISSING", "UNKNOWN") if s in states), "VALID")
    current = [
        name for name, row in rows.items()
        if row["signature"] is not None and row["signature"] != baseline.get(name)
    ]
    key = request.get("snapshot")
    hashes = request.get("hashes")
    best_members = int(request.get("best_members") or 0)

    if key:
        for stale in private.glob("snapshot-*"):
            if stale.name != key:
                shutil.rmtree(stale, ignore_errors=True)

    restored = False
    cur_members, cur_bytes = _richness_score(rows, targets)
    member_regression = bool(
        state == "VALID" and key and best_members > 0 and cur_members < best_members
    )

    if (
        request.get("restore")
        and (state in {"INVALID", "MISSING"} or member_regression)
        and "UNKNOWN" not in states
        and key
    ):
        source = private / key
        prepared = []
        try:
            for i, name in enumerate(targets):
                dst = safe_target(root, name)
                if harden and dst.exists() and not dst.is_file():
                    return {"rows": rows, "state": state, "current": current, "restored": False}
                dst.parent.mkdir(parents=True, exist_ok=True)
                with NamedTemporaryFile(dir=dst.parent, prefix=".ple-restore-", delete=False) as f:
                    prepared.append((Path(f.name), dst))
                    with (source / str(i)).open("rb") as original:
                        shutil.copyfileobj(original, f)
            if harden and hashes != [_digest(t) for t, _ in prepared]:
                return {"rows": rows, "state": state, "current": current, "restored": False}
            for temp, dst in prepared:
                os.replace(temp, dst)
            restored = True
        finally:
            for temp, _ in prepared:
                temp.unlink(missing_ok=True)
        check = probe(root, private, {**request, "snapshot": None, "restore": False, "force": True})
        return {**check, "restored": restored, "snapshot": key, "best_members": best_members}

    # Only advance the protected snapshot if the new valid set does NOT drop archive members
    if (
        state == "VALID"
        and not member_regression
        and any(rows[n].get("signature") != previous.get(n, {}).get("signature") for n in targets)
    ):
        if cur_bytes <= MAX_SNAPSHOT_BYTES:
            new = Path(mkdtemp(prefix="snapshot-", dir=private))
            try:
                for i, name in enumerate(targets):
                    shutil.copyfile(safe_target(root, name), new / str(i))
                if all(fingerprint(safe_target(root, n)) == rows[n]["signature"] for n in targets):
                    hashes = [_digest(new / str(i)) for i in range(len(targets))]
                    key = new.name
                    best_members = max(best_members, cur_members)
                else:
                    shutil.rmtree(new, ignore_errors=True)
                    state = "UNKNOWN"
            except OSError:
                shutil.rmtree(new, ignore_errors=True)

    return {
        "rows": rows,
        "state": state,
        "snapshot": key,
        "hashes": hashes,
        "best_members": best_members,
        "member_regression": member_regression,
        "current": current,
        "restored": restored,
    }


def main() -> None:
    request = json.loads(sys.argv[1])
    root = Path(request["root"]).resolve(strict=True)
    private = Path(__file__).parent.resolve()
    print(json.dumps(probe(root, private, request), ensure_ascii=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
