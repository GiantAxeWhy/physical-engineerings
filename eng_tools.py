"""On-demand engineering inspection in the task container. JSON in, one JSON page out."""

from __future__ import annotations

import contextlib
import csv
import gzip
import hashlib
import importlib.util
import json
import math
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import defaultdict
from itertools import product
from pathlib import Path
from xml.etree import ElementTree as ET

PAGE_BYTES = 6144
CACHE_SLOTS = 32
CACHE_ENTRY_BYTES = 4 * 1024**2
CLAUSE = re.compile(
    r"\b(shall(?: not)?|must|required|prohibited|not permitted|forbidden|minimum|"
    r"maximum|clearance|separation|limit|code|standard|register|schedule|"
    r"not allowed|exempt|except|unless)\b",
    re.I,
)
PLAIN = {".txt", ".md", ".json", ".yaml", ".yml", ".html", ".xml", ".csv", ".tsv"}
BOOK = {".xlsx", ".xlsm"}
ERROR = re.compile(r"#(?:REF!|DIV/0!|NAME\?|VALUE!|N/A\b|NUM!|NULL!|SPILL!|CALC!)", re.I)
CELL = re.compile(r"^\$?([A-Z]+)\$?([1-9]\d*)$", re.I)


def unknown(reason, **data):
    return {"status": "UNKNOWN", "warnings": [str(reason)[:400]], **data}


def available(module):
    return importlib.util.find_spec(module) is not None


def capabilities():
    modules = {
        "pymupdf": "fitz",
        "pil": "PIL",
        **{k: k for k in ("pdfplumber", "pypdf", "openpyxl", "ezdxf", "ifcopenshell", "trimesh")},
    }
    return {
        **{k: available(v) for k, v in modules.items()},
        **{k: bool(shutil.which(k)) for k in ("soffice", "pdftoppm")},
    }


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def page(rows, args, label, count="total", budget=PAGE_BYTES - 850):
    start = max(0, int(args.get("cursor", 0)))
    limit = max(1, min(100, int(args.get("limit", 30))))
    selected, size, total = [], 0, 0
    full = False
    for total, row in enumerate(rows, 1):
        if total <= start or full:
            continue
        length = len(compact(row).encode())
        if length > budget:
            row = {k: v for k, v in row.items() if len(compact(v).encode()) < 512}
            row["warning"] = "Large record; use a narrower range or view."
            length = len(compact(row).encode())
        if size + length > budget or len(selected) >= limit:
            full = True
            continue
        selected.append(row)
        size += length + 1
    end = start + len(selected)
    return {label: selected, count: total, "next_cursor": str(end) if end < total else None}


def index(scratch):
    path = scratch / "index.json"
    return json.loads(path.read_text()) if path.exists() else {}


def source_location(ref, scratch):
    base, _, member = ref.partition("::")
    pathname = index(scratch).get(base, base) if re.fullmatch(r"f\d+", base) else base
    return Path(pathname).resolve(), member


@contextlib.contextmanager
def source(ref, scratch):
    path, member = source_location(ref, scratch)
    if not member:
        yield path
        return
    with zipfile.ZipFile(path) as archive, tempfile.TemporaryDirectory(dir=scratch) as folder:
        # The member name is only a lookup key. Never extract its path onto the filesystem.
        dest = Path(folder) / ("member" + Path(member).suffix)
        with archive.open(member) as src, dest.open("wb") as out:
            shutil.copyfileobj(src, out)
        yield dest


def sheet_paths(z):
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    paths = {
        r.get("Id"): posixpath.normpath(posixpath.join("xl", r.get("Target"))).lstrip("/")
        for r in rels
    }
    sheets = ET.fromstring(z.read("xl/workbook.xml")).findall(".//{*}sheet")
    return {
        s.get("name"): paths[next(v for k, v in s.attrib.items() if k.endswith("}id"))]
        for s in sheets
    }


def inventory(args, scratch, workdir):
    explicit_roots = bool(args.get("roots"))
    roots = args.get("roots")
    if not roots:
        roots = (["/app", "/filesystem", "/workspace", "/data"] if Path(workdir).resolve() == Path("/")
                 else [workdir, "/app/files", "/filesystem"])
    seen = set()
    visited = set()
    warnings = []

    def skip_dir(path):
        return path == scratch or any(
            parent.parent == Path("/tmp").resolve() and parent.name.startswith("_ple_")
            for parent in (path, *path.parents)
        )

    for raw_root in roots:
        try:
            root = Path(raw_root).resolve()
            if not root.exists() or skip_dir(root):
                continue
            if root.is_file():
                seen.add(str(root))
                continue
        except OSError as exc:
            if explicit_roots:
                warnings.append(f"Skipped unreadable root {raw_root}: {exc}")
            continue
        for parent, dirs, files in os.walk(root):
            if parent in visited:
                dirs.clear()
                continue
            visited.add(parent)
            dirs[:] = [d for d in dirs if not d.startswith(".") and not skip_dir(Path(parent, d))]
            for name in files:
                path = Path(parent, name)
                try:
                    if not name.startswith(".") and not path.is_symlink() and path.is_file():
                        seen.add(str(path))
                except OSError:
                    continue
    lookup = index(scratch)
    handles = {v: k for k, v in lookup.items()}
    files = sorted(seen)
    for path in files:
        if path not in handles:
            handle = f"f{len(lookup) + 1:03d}"
            handles[path] = handle
            lookup[handle] = path
    with tempfile.NamedTemporaryFile(mode="w", dir=scratch, delete=False) as out:
        json.dump(lookup, out)
    os.replace(out.name, scratch / "index.json")

    def records():
        for filename in files:
            path = Path(filename)
            ext = path.suffix.lower()
            ref = handles[filename]
            row = dict(ref=ref, path=filename, extension=ext, size=path.stat().st_size)
            try:
                if ext in BOOK and row["size"] <= 5_000_000:
                    with zipfile.ZipFile(path) as z:
                        row["sheets"] = list(sheet_paths(z))
                if ext == ".pdf" and available("fitz"):
                    import fitz

                    with fitz.open(path) as doc:
                        row["pages"] = len(doc)
                elif ext == ".pdf" and available("pypdf") and row["size"] <= 5_000_000:
                    import pypdf

                    with path.open("rb") as inp:
                        row["pages"] = len(pypdf.PdfReader(inp).pages)
            except Exception as exc:
                row["warning"] = type(exc).__name__
            yield row
            if ext == ".zip":
                try:
                    with zipfile.ZipFile(path) as z:
                        for info in sorted(z.infolist(), key=lambda v: v.filename):
                            if not info.is_dir():
                                yield dict(
                                    ref=ref + "::" + info.filename,
                                    size=info.file_size,
                                    extension=Path(info.filename).suffix.lower(),
                                )
                except zipfile.BadZipFile:
                    yield dict(ref=ref, warning="invalid archive")

    result = {**page(records(), args, "files"), "capabilities": capabilities()}
    if warnings:
        result["warnings"] = warnings
    return result


def coord(cell):
    match = CELL.fullmatch(cell)
    if not match:
        raise ValueError("Expected A1 cell address")
    col = 0
    for c in match[1].upper():
        col = col * 26 + ord(c) - 64
    return int(match[2]), col


def sheet_cell(address, default):
    bits = address.rsplit("!", 1)
    return (
        (bits[0].strip("'").replace("''", "'"), bits[1]) if len(bits) == 2 else (default, bits[0])
    )


def xml_cells(path):
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            with z.open("xl/sharedStrings.xml") as f:
                for _, node in ET.iterparse(f):
                    if node.tag.endswith("}si"):
                        shared.append("".join(t.text or "" for t in node.findall(".//{*}t")))
                        node.clear()
        for sheet, target in sheet_paths(z).items():
            with z.open(target) as f:
                for _, node in ET.iterparse(f):
                    if not node.tag.endswith("}c"):
                        if node.tag.endswith("}row"):
                            node.clear()
                        continue
                    t = node.get("t")
                    v = node.findtext("{*}v")
                    formula = node.find("{*}f")
                    if t == "inlineStr":
                        v = "".join(n.text or "" for n in node.findall(".//{*}t"))
                    elif t == "s" and v is not None:
                        v = shared[int(v)]
                    elif v is not None and t in (None, "n") and v:
                        v = float(v)
                    elif t == "b":
                        v = v == "1"
                    yield (
                        sheet,
                        node.get("r"),
                        None if formula is None else "=" + (formula.text or ""),
                        v,
                    )
                    node.clear()


def workbook_cells(path):
    if not available("openpyxl"):
        yield from xml_cells(path)
        return
    import openpyxl

    with contextlib.ExitStack() as stack:
        books = [
            openpyxl.load_workbook(
                stack.enter_context(path.open("rb")), read_only=True, data_only=cached
            )
            for cached in (False, True)
        ]
        for book in books:
            stack.callback(book.close)
        for ws in books[0]:
            cached_ws = books[1][ws.title]
            # Some writers supply stale sheet dimensions. Stream actual XML rows.
            ws.reset_dimensions()
            cached_ws.reset_dimensions()
            for row, caches in zip(ws.rows, cached_ws.rows):
                for c, cached in zip(row, caches):
                    if c.value is not None:
                        yield (
                            ws.title,
                            c.coordinate,
                            c.value if c.data_type == "f" else None,
                            cached.value,
                        )


def cells(path, args):
    with zipfile.ZipFile(path) as z:
        sheets = list(sheet_paths(z))
    rng = args.get("range", "")
    sheet, region = (rng, "") if rng in sheets else sheet_cell(rng, sheets[0])
    if sheet not in sheets:
        return unknown("unknown sheet")
    bounds = None
    if region:
        first, *last = region.split(":")
        bounds = coord(first), coord(last[0] if last else first)
    stats = {
        s: dict(
            sheet=s,
            rows=0,
            cols=0,
            formula_count=0,
            error_count=0,
            error_cells=[],
            hardcoded_total_count=0,
            hardcoded_totals=[],
        )
        for s in sheets
    }
    # Labels can follow numbers and can identify an entire totals column.
    total_rows, total_cols = set(), set()
    for s, addr, _, value in workbook_cells(path):
        if isinstance(value, str) and re.search(r"\b(total|sum|subtotal)\b", value, re.I):
            r, c = coord(addr)
            total_rows.add((s, r))
            if r == 1:
                total_cols.add((s, c))

    def records():
        for s, addr, formula, cached in workbook_cells(path):
            r, c = coord(addr)
            info = stats[s]
            info["rows"], info["cols"] = max(info["rows"], r), max(info["cols"], c)
            info["formula_count"] += int(formula is not None)
            for flag, counter, key in (
                (
                    ERROR.search(str(formula)) or ERROR.search(str(cached)),
                    "error_count",
                    "error_cells",
                ),
                (
                    not formula
                    and type(cached) in (int, float)
                    and ((s, r) in total_rows or (s, c) in total_cols),
                    "hardcoded_total_count",
                    "hardcoded_totals",
                ),
            ):
                if flag:
                    info[counter] += 1
                    if len(info[key]) < 10:
                        info[key].append(addr)
            if s == sheet and (
                not bounds
                or bounds[0][0] <= r <= bounds[1][0]
                and bounds[0][1] <= c <= bounds[1][1]
            ):
                yield dict(sheet=s, cell=addr, formula=formula, cached_value=cached)

    result = page(records(), args, "cells", budget=3000)
    result["sheets"] = [stats[sheet]] if rng else list(stats.values())[:12]
    if not rng and len(stats) > 12:
        result["warnings"] = ["Additional sheet summaries available by sheet name."]
    return result


def _table_rows(rows, caption="", footnote="", **where):
    rows = iter(rows)
    header = next(rows, None)
    if header is None:
        return
    for n, row in enumerate(rows, 2):
        yield {
            **where,
            "row": n,
            "header": str(header)[:400],
            "text": str(row)[:900],
            "caption": caption[:300],
            "footnote": footnote[:300],
        }


def pdf_records(path, args, warnings):
    tables = args.get("kind") == "table"
    empty = []
    engines = ("pdfplumber", "fitz") if tables else ("fitz", "pdfplumber", "pypdf")
    for engine in engines:
        if not available(engine):
            continue
        try:
            with contextlib.ExitStack() as stack:
                if engine == "fitz":
                    import fitz

                    doc = stack.enter_context(fitz.open(path))
                    pages = doc
                elif engine == "pdfplumber":
                    import pdfplumber

                    pages = stack.enter_context(pdfplumber.open(path)).pages
                else:
                    import pypdf

                    pages = pypdf.PdfReader(stack.enter_context(path.open("rb"))).pages
                for i, pg in enumerate(pages, 1):
                    if args.get("page", i) != i:
                        continue
                    if tables:
                        page_text = pg.get_text() if engine == "fitz" else pg.extract_text()
                        if not (page_text or "").strip():
                            empty.append(i)
                        for t in pg.find_tables().tables if engine == "fitz" else pg.find_tables():
                            x0, y0, x1, y1 = t.bbox
                            if engine == "fitz":
                                bounds = pg.rect
                                above = pg.get_textbox((0, max(0, y0 - 45), bounds.width, y0))
                                below = pg.get_textbox((0, y1, bounds.width, y1 + 60))
                            else:

                                def nearby(lo, hi):
                                    box = (
                                        pg.bbox[0],
                                        max(pg.bbox[1], lo),
                                        pg.bbox[2],
                                        min(pg.bbox[3], hi),
                                    )
                                    return (
                                        pg.crop(box).extract_text() or "" if box[1] < box[3] else ""
                                    )

                                above, below = nearby(y0 - 45, y0), nearby(y1, y1 + 60)
                            yield from _table_rows(t.extract(), above, below, page=i, bbox=t.bbox)
                    elif engine == "fitz":
                        blocks = [b for b in pg.get_text("blocks") if b[6] == 0 and b[4].strip()]
                        if not blocks:
                            empty.append(i)
                        for block in blocks:
                            yield dict(page=i, bbox=display_box(pg, block[:4]), text=block[4])
                    else:
                        value = pg.extract_text() or ""
                        if not value.strip():
                            empty.append(i)
                        yield dict(page=i, text=value)
            if empty:
                warnings.append("scanned_or_empty_text_pages: " + ",".join(map(str, empty[:40])))
            return
        except Exception as exc:
            warnings.append(f"{engine}: {type(exc).__name__}")
    warnings.append("PDF extraction unavailable or incomplete")


def docx_records(path, tables, warnings):
    def txt(node):
        return "".join(n.text or "" for n in node.iter() if n.tag.endswith("}t"))

    def records(container, citation):
        blocks = list(container)
        for i, node in enumerate(blocks):
            if node.tag.endswith("}tbl"):
                rows = [[txt(c) for c in row.findall("{*}tc")] for row in node.findall("{*}tr")]
                if tables:
                    yield from _table_rows(
                        rows,
                        txt(blocks[i - 1]) if i else "",
                        txt(blocks[i + 1]) if i + 1 < len(blocks) else "",
                        citation=citation, block=i + 1,
                    )
                else:
                    for r, row in enumerate(rows, 1):
                        yield dict(citation=citation, block=i + 1, row=r, text=" | ".join(row))
            elif not tables:
                yield dict(citation=citation, block=i + 1, text=txt(node))

    with zipfile.ZipFile(path) as archive:
        parts = ["word/document.xml", *sorted(name for name in archive.namelist()
                 if re.fullmatch(r"word/(?:(?:header|footer)[^/]*|footnotes|endnotes)\.xml", name))]
        for name in parts:
            try:
                root = ET.fromstring(archive.read(name))
                if name == "word/document.xml":
                    yield from records(root.find("{*}body"), "document")
                elif name in ("word/footnotes.xml", "word/endnotes.xml"):
                    kind = Path(name).stem[:-1]
                    for note in root.findall("{*}" + kind):
                        note_id = next(
                            (v for k, v in note.attrib.items() if k.rsplit("}", 1)[-1] == "id"), "?"
                        )
                        yield from records(note, f"{kind}:{note_id}")
                else:
                    yield from records(root, Path(name).stem)
            except (ET.ParseError, KeyError, OSError, RuntimeError, zipfile.BadZipFile, TypeError) as exc:
                warnings.append(f"{name}: {type(exc).__name__}")


def workbook_tables(path):
    from itertools import groupby

    for sheet, cells_in_sheet in groupby(workbook_cells(path), key=lambda c: c[0]):

        def rows():
            for n, contents in groupby(cells_in_sheet, key=lambda c: coord(c[1])[0]):
                row = [
                    (addr, str(value if value is not None else formula or ""))
                    for _, addr, formula, value in contents
                ]
                yield n, row

        previous, header, caption = "", "", ""
        table = iter(rows())
        current = next(table, None)
        while current:
            n, data = current
            following = next(table, None)
            value = " | ".join(v for _, v in data)
            if not header:
                if len(data) == 1 and following and len(following[1]) > 1:
                    caption = value
                else:
                    header = value
            note = ""
            if following and (
                len(following[1]) == 1
                or re.match(r"note|footnote|except|unless|[*†]", following[1][0][1], re.I)
            ):
                note = " | ".join(v for _, v in following[1])
            yield dict(
                sheet=sheet,
                row=n,
                cell=data[0][0] + ":" + data[-1][0],
                header=header[:350],
                caption=caption[:180],
                footnote=note[:350],
                preceding=previous[:150],
                text=value,
            )
            if following and following[0] > n + 1:
                header, caption = "", ""
            previous, current = value, following


def text_records(path, args, warnings):
    ext = path.suffix.lower()
    tables = args.get("kind") == "table"
    if ext == ".pdf":
        yield from pdf_records(path, args, warnings)
    elif ext == ".docx":
        yield from docx_records(path, tables, warnings)
    elif ext in BOOK:
        if tables:
            yield from workbook_tables(path)
        else:
            for sheet, addr, formula, cached in workbook_cells(path):
                yield dict(
                    sheet=sheet,
                    cell=addr,
                    text=str(cached if cached is not None else formula or ""),
                )
    elif ext in PLAIN:
        with path.open(encoding="utf-8-sig", errors="replace") as f:
            if tables:
                if ext in (".csv", ".tsv"):
                    yield from _table_rows(csv.reader(f, delimiter="," if ext == ".csv" else "\t"))
                return
            line, offset = 1, 0
            while chunk := f.readline(32768):
                yield dict(line=line, char=offset, text=chunk)
                if chunk.endswith("\n"):
                    line, offset = line + 1, 0
                else:
                    offset += len(chunk)
    else:
        warnings.append("unsupported format: " + ext)


def cached_records(ref, args, scratch, warnings):
    # Pi starts a new helper process on every call. Use fixed-size scratch slots and
    # publish each complete stream atomically so concurrent readers see a single version.
    path, member = source_location(ref, scratch)
    stat = path.stat()
    identity = [str(path), member, args.get("kind") == "table", args.get("page")]
    key = [*identity, stat.st_mtime_ns, stat.st_size]
    slot = hashlib.sha256(compact(identity).encode()).digest()[0] % CACHE_SLOTS
    cache = scratch / f"records-{slot}.gz"
    try:
        reader = gzip.open(cache, "rt", encoding="utf-8")
    except FileNotFoundError:
        reader = None
    if reader is not None:
        with reader:
            if json.loads(reader.readline()) == key:
                for line in reader:
                    record = json.loads(line)
                    if isinstance(record, list):
                        warnings.extend(record)
                    else:
                        yield record
                return

    raw = tempfile.NamedTemporaryFile(dir=scratch, delete=False)
    staging = Path(raw.name)
    try:
        with raw, gzip.open(raw, "wt", encoding="utf-8", compresslevel=1) as out:
            out.write(compact(key) + "\n")
            with source(ref, scratch) as local:
                for record in text_records(local, args, warnings):
                    if raw.tell() < CACHE_ENTRY_BYTES:
                        out.write(compact(record) + "\n")
                    yield record
            out.write(compact(warnings) + "\n")
        if staging.stat().st_size < CACHE_ENTRY_BYTES:
            staging.replace(cache)
    finally:
        staging.unlink(missing_ok=True)


def indexed_refs(scratch, warnings):
    for ref, name in index(scratch).items():
        if Path(name).suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(name) as z:
                    for info in z.infolist():
                        if not info.is_dir():
                            yield ref + "::" + info.filename
            except (OSError, zipfile.BadZipFile) as exc:
                warnings.append(f"{name}: {type(exc).__name__}")
        else:
            yield ref


def find(args, scratch):
    query = args.get("query", "")
    try:
        pattern = re.compile(query, re.I)
    except re.error:
        pattern = re.compile(re.escape(query), re.I)
    warnings = []
    refs = args.get("refs") or ([args["ref"]] if args.get("ref") else indexed_refs(scratch, warnings))

    def matches():
        for ref in refs:
            notes = []
            try:
                for row in cached_records(ref, args, scratch, notes):
                    value = row.pop("text", "")
                    for offset in range(0, max(1, len(value)), 800):
                        snippet = value[max(0, offset - 120) : offset + 800]
                        context = " ".join(
                            [
                                snippet,
                                *(
                                    str(row.get(k, ""))
                                    for k in ("header", "caption", "footnote")
                                ),
                            ]
                        )
                        if pattern.search(context) and (
                            args.get("kind") != "clause" or CLAUSE.search(context)
                        ):
                            yield dict(ref=ref, **row, text=snippet)
            except Exception as exc:
                notes.append(type(exc).__name__)
            warnings.extend(f"{ref}: {note}" for note in notes)

    # Continue long warning lists after all matches, preserving named extraction failures.
    cursor = str(args.get("cursor", 0))
    warning_page = cursor.startswith("warnings:")
    start = int(cursor[9:]) if warning_page else 0
    result = page(matches(), {**args, "cursor": 0 if warning_page else cursor},
                  "matches", "total_matches", budget=3800)
    if warning_page:
        result.update(matches=[], next_cursor=None)
    result["warnings"] = warnings[start:start + 8]
    if not result["next_cursor"] and start + 8 < len(warnings):
        result["next_cursor"] = f"warnings:{start + 8}"
    return result


def bounds(points):
    return [
        min(p[0] for p in points),
        min(p[1] for p in points),
        max(p[0] for p in points),
        max(p[1] for p in points),
    ]


def display_box(pg, box):
    import fitz

    rect = fitz.Rect(box) * pg.rotation_matrix
    return [max(0, min(1, n / d)) for n, d in zip(rect, (pg.rect.width, pg.rect.height) * 2)]


def pdf_entities(path, args):
    import fitz

    n = int(args.get("page", 1))
    if n < 1:
        raise ValueError("page starts at 1")
    with fitz.open(path) as doc:
        pg = doc[n - 1]
        common = dict(
            page=n, space="display", units="pt", page_size=[pg.rect.width, pg.rect.height]
        )
        for i, block in enumerate(pg.get_text("blocks"), 1):
            if block[6] == 0:
                yield dict(
                    common,
                    id=f"p{n}_t{i:03}",
                    kind="text",
                    text=block[4][:700],
                    bbox=display_box(pg, block[:4]),
                )
        i = 0

        def norm(p):
            p = fitz.Point(p) * pg.rotation_matrix
            return [p.x / pg.rect.width, p.y / pg.rect.height]

        for drawing in pg.get_drawings():
            for item in drawing["items"]:
                if item[0] == "l":
                    pts = list(map(norm, item[1:3]))
                elif item[0] == "re":
                    rect = item[1]
                    pts = list(map(norm, (rect.tl, rect.tr, rect.br, rect.bl, rect.tl)))
                else:
                    continue
                i += 1
                yield dict(common, id=f"p{n}_v{i:03}", kind=item[0], points=pts, bbox=bounds(pts))
        for i, annot in enumerate(pg.annots() or [], 1):
            yield dict(
                common,
                id=f"p{n}_a{i:03}",
                kind="annotation",
                text=annot.info.get("content", "")[:700],
                bbox=display_box(pg, annot.rect),
            )


# DXF affine matrices map local XY into the containing model/paper space.
IDENTITY = (1, 0, 0, 1, 0, 0)
DXF_UNITS = {
    1: ("in", 0.0254),
    2: ("ft", 0.3048),
    3: ("mi", 1609.344),
    4: ("mm", 0.001),
    5: ("cm", 0.01),
    6: ("m", 1.0),
    7: ("km", 1000.0),
    8: ("microinch", 2.54e-8),
    9: ("mil", 2.54e-5),
    10: ("yd", 0.9144),
    11: ("angstrom", 1e-10),
    12: ("nm", 1e-9),
    13: ("micron", 1e-6),
    14: ("dm", 0.1),
    15: ("dam", 10.0),
    16: ("hm", 100.0),
    17: ("Gm", 1e9),
    18: ("AU", 149597870700.0),
    19: ("ly", 9.4607304725808e15),
    20: ("pc", 3.085677581491367e16),
    21: ("US survey ft", 1200 / 3937),
    22: ("US survey in", 100 / 3937),
    23: ("US survey yd", 3600 / 3937),
    24: ("US survey mi", 6336000 / 3937),
}


def transform(matrix, point):
    a, b, c, d, x, y = matrix
    return (a * point[0] + c * point[1] + x, b * point[0] + d * point[1] + y)


def compose(m, n):
    a, b, c, d, x, y = n
    A, B, C, D, _, _ = m
    return A * a + C * b, B * a + D * b, A * c + C * d, B * c + D * d, *transform(m, (x, y))


def dxf_tags(path):
    """Normalize binary/modern DXF through ezdxf; accept simple ASCII pairs without it."""
    if available("ezdxf"):
        import ezdxf
        import io

        try:
            doc = ezdxf.readfile(path)
            stream = io.StringIO()
            doc.write(stream)
            stream.seek(0)
        except (OSError, ezdxf.DXFError, ValueError):
            stream = path.open(encoding="utf-8", errors="replace")
    else:
        stream = path.open(encoding="utf-8", errors="replace")
    with stream:
        for code, value in zip(stream, stream):
            yield int(code.strip()), value.strip()


def dxf_records(path):
    name, tags = "", []
    for code, value in dxf_tags(path):
        if code == 0:
            if name:
                yield name, tags
            name, tags = value, []
        else:
            tags.append((code, value))
    if name:
        yield name, tags


def dxf_entities(path):
    units, section, block = 0, "", None
    blocks, top = {}, []
    records = dxf_records(path)
    for name, tags in records:
        if name == "POLYLINE":
            # Legacy polylines store a dummy origin and separate VERTEX records.
            tags = [(k, v) for k, v in tags if k not in (10, 20)]
            for part, vertex in records:
                if part == "SEQEND":
                    break
                if part != "VERTEX":
                    raise ValueError("incomplete DXF POLYLINE")
                tags.extend((k, v) for k, v in vertex
                            if k in (10, 20, 40, 41, 42) or (k == 30 and float(v)))
            else:
                raise ValueError("unterminated DXF POLYLINE")
        d = dict(tags)
        if name == "SECTION":
            section = d.get(2)
            for n, tag in enumerate(tags[:-1]):
                if tag == (9, "$INSUNITS"):
                    units = int(tags[n + 1][1])
        elif name == "BLOCK" and section == "BLOCKS":
            block = []
            blocks[d[2]] = ((float(d.get(10, 0)), float(d.get(20, 0))), block, float(d.get(30, 0)))
        elif name == "ENDBLK":
            block = None
        elif block is not None:
            block.append((name, tags))
        elif section == "ENTITIES" and name != "ENDSEC":
            top.append((name, tags))
    unit, meters = DXF_UNITS.get(units, ("unknown", None))

    def walk(
        entries,
        mat,
        prefix="",
        space="modelspace",
        parent_layer="0",
        seen=(),
        layout=None,
        approximate=False,
    ):
        for i, (kind, pairs) in enumerate(entries, 1):
            d = dict(pairs)

            def num(k, default=0):
                return float(d.get(k, default))

            key = prefix + d.get(5, f"e{i:03}")
            layer = d.get(8, "0")
            space_here = (
                space
                if prefix
                else (
                    "paperspace"
                    if d.get(67) == "1" or d.get(410, "model").lower() != "model"
                    else "modelspace"
                )
            )
            row = dict(
                id=key,
                kind=kind,
                layer=parent_layer if layer == "0" else layer,
                space=space_here,
                layout=layout or d.get(410, space_here),
                units=unit,
                meters_per_unit=meters,
            )
            required = {10, 20}
            if kind == "LINE":
                required.update((11, 21))
            if kind in ("CIRCLE", "ARC"):
                required.add(40)
            if (
                approximate
                or not required.issubset(d)
                or num(30)
                or num(31)
                or num(38)
                or num(39)
                or any(num(k, v) != v for k, v in ((210, 0), (220, 0), (230, 1)))
            ):
                row["approximate"] = True
            local = (num(10), num(20))
            pt = transform(mat, local)
            pts = [pt]
            if kind == "INSERT":
                child = d.get(2)
                row.update(block=child, rotation=num(50), scale=[num(41, 1), num(42, 1)])
                expandable = child in blocks and child not in seen and len(seen) < 32
                if (expandable and num(70, 1) == num(71, 1) == 1 and not blocks[child][2]
                        and not row.get("approximate") and num(66) == 0):
                    row["child_count"] = len(blocks[child][1])
                yield dict(row, points=pts, bbox=bounds(pts))
                if expandable:
                    base, contents, _ = blocks[child]
                    ang = math.radians(num(50))
                    a, b = math.cos(ang) * num(41, 1), math.sin(ang) * num(41, 1)
                    c, f = -math.sin(ang) * num(42, 1), math.cos(ang) * num(42, 1)
                    child_mat = (
                        a,
                        b,
                        c,
                        f,
                        local[0] - a * base[0] - c * base[1],
                        local[1] - b * base[0] - f * base[1],
                    )
                    yield from walk(
                        contents,
                        compose(mat, child_mat),
                        key + "/",
                        space_here,
                        row["layer"],
                        (*seen, child),
                        row["layout"],
                        row.get("approximate", False),
                    )
                continue
            elif kind == "LINE":
                pts.append(transform(mat, (num(11), num(21))))
            elif kind in ("LWPOLYLINE", "POLYLINE"):
                xs = [float(v) for k, v in pairs if k == 10]
                ys = [float(v) for k, v in pairs if k == 20]
                pts = [transform(mat, p) for p in zip(xs, ys)]
                if int(num(70)) & 1 and pts:
                    pts.append(pts[0])
                if (len(xs) != len(ys) or int(num(90, len(xs))) != len(xs)
                        or int(num(70)) & ~(1 | 128)
                        or any(float(v) for k, v in pairs if k in (40, 41, 42, 43))):
                    row["approximate"] = True
            elif kind in ("CIRCLE", "ARC"):
                radius = num(40)
                row["center"] = pt
                a, b, c, f, _, _ = mat
                uniform = (
                    math.isclose(math.hypot(a, b), math.hypot(c, f)) and abs(a * c + b * f) < 1e-9
                )
                start, end = (num(50), num(51)) if kind == "ARC" else (0, 360)
                if kind == "ARC":
                    row.update(start_deg=start, end_deg=end, local_radius=radius)
                if end <= start:
                    end += 360
                pts = []
                for n in range(73):
                    ang = math.radians(start + (end - start) * n / 72)
                    pts.append(
                        transform(
                            mat,
                            (local[0] + radius * math.cos(ang), local[1] + radius * math.sin(ang)),
                        )
                    )
                if kind == "CIRCLE" and uniform:
                    row["radius"] = radius * math.hypot(a, b)
                else:
                    row["approximate"] = True
            elif kind in ("TEXT", "MTEXT", "DIMENSION"):
                row["text"] = "".join(v for k, v in pairs if k in (1, 3))
                if kind == "DIMENSION":
                    row["measurement"] = d.get(42)
            elif kind != "POINT":
                continue
            if pts:
                yield dict(row, points=pts, bbox=bounds(pts))

    return walk(top, IDENTITY)


def step_args(text):
    """Split STEP arguments at top-level commas, respecting nested tuples and quoted text."""

    tokens, start, depth, quoted = [], 0, 0, False
    for i, char in enumerate(text):
        if char == "'":
            quoted = not quoted
        elif not quoted:
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char == "," and depth == 0:
                tokens.append(text[start:i].strip())
                start = i + 1
    return tokens + [text[start:].strip()]


def step_statements(path):
    """Stream statements without splitting on semicolons in STEP string literals."""
    pieces, size, quoted = [], 0, False
    with path.open(encoding="utf-8", errors="replace") as f:
        while chunk := f.read(65536):
            start = 0
            for match in re.finditer("[';]", chunk):
                if match[0] == "'":
                    quoted = not quoted
                elif not quoted:
                    stop = match.start()
                    if size + stop - start <= 1_000_000:
                        yield "".join(pieces) + chunk[start:stop]
                    pieces.clear()
                    size, start = 0, stop + 1
            size += len(chunk) - start
            if size <= 1_000_000:
                pieces.append(chunk[start:])
            else:
                pieces.clear()  # Tessellated coordinate arrays are read by the geometry kernel.


def step_model(path):
    relevant = {
        "IFCLOCALPLACEMENT",
        "IFCAXIS2PLACEMENT3D",
        "IFCCARTESIANPOINT",
        "IFCDIRECTION",
        "IFCUNITASSIGNMENT",
        "IFCSIUNIT",
        "IFCPROPERTYSINGLEVALUE",
    }
    records = {}
    for stmt in step_statements(path):
        match = re.search(r"(#\d+)\s*=\s*(IFC\w+)\s*\((.*)\)\s*$", stmt, re.I | re.S)
        if match:
            ref, kind, fields = match.groups()
            kind = kind.upper()
            if kind in relevant or fields.lstrip().startswith("'"):
                records[ref] = kind, step_args(fields)
    return records


def _matches_attributes(row, args):
    return all(
        k not in args or str(row.get(k, "")).casefold() == args[k].casefold()
        for k in ("ifc_class", "storey", "layer")
    )


def ifc_entities(path, args):
    data = step_model(path)
    parents, properties = {}, defaultdict(dict)
    factor = None

    def attrs(ref):
        return data.get(ref, ("", []))[1]

    def refs(value):
        return re.findall(r"#\d+", value)

    def label(v):
        return v.strip("'").replace("''", "'") if v not in ("$", "*") else ""

    for _, (kind, v) in data.items():
        if kind == "IFCUNITASSIGNMENT":
            for ref in refs(v[0]):
                unit = attrs(ref)
                if len(unit) > 3 and unit[1] == ".LENGTHUNIT." and unit[3] == ".METRE.":
                    factor = {"$": 1.0, ".MILLI.": 0.001, ".CENTI.": 0.01, ".KILO.": 1000.0}.get(
                        unit[2]
                    )
        if kind in ("IFCRELCONTAINEDINSPATIALSTRUCTURE", "IFCRELAGGREGATES") and len(v) >= 6:
            parent, kids = (v[5], v[4]) if "CONTAINED" in kind else (v[4], v[5])
            parents.update((kid, parent) for kid in refs(kids))
        if kind == "IFCRELDEFINESBYPROPERTIES" and len(v) >= 6:
            pset = attrs(v[5])
            if len(pset) >= 5:
                for prop in refs(pset[-1]):
                    vals = attrs(prop)
                    if len(vals) >= 3:
                        for child in refs(v[4]):
                            properties[child][label(vals[0])] = vals[2][:120]

    def vec(ref):
        vals = attrs(ref)
        if not vals:
            return None
        nums = [float(n) for n in vals[0].strip("()").split(",")]
        return (nums + [0.0] * 3)[:3]

    def unit(v):
        length = math.hypot(*v)
        return [n / length for n in v]

    def cross(a, b):
        return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]

    def origin(ref):
        point, used = [0.0, 0.0, 0.0], set()
        while ref != "$":
            if ref in used or data.get(ref, ("",))[0] != "IFCLOCALPLACEMENT":
                return None
            used.add(ref)
            parent, axis = attrs(ref)
            place = attrs(axis)
            if len(place) != 3:
                return None
            xyz = vec(place[0])
            if xyz is None:
                return None
            z, raw = unit(vec(place[1]) or [0, 0, 1]), vec(place[2]) or [1, 0, 0]
            y = unit(cross(z, raw))
            x = cross(y, z)
            point = [
                xyz[i] + sum(axis[i] * v for axis, v in zip((x, y, z), point)) for i in range(3)
            ]
            ref = parent
        return point

    model = None
    if available("ifcopenshell"):
        import ifcopenshell
        import ifcopenshell.util.unit

        try:
            model = ifcopenshell.open(str(path))
        except (RuntimeError, ValueError):
            pass  # Still expose readable STEP records and mark absent geometry as unknown.
        if model is not None and model.by_type("IfcUnitAssignment"):
            factor = ifcopenshell.util.unit.calculate_unit_scale(model)
    for ref, (kind, vals) in data.items():
        if (
            len(vals) < 5
            or not vals[0].startswith("'")
            or kind.startswith(("IFCREL", "IFCPROPERTY"))
        ):
            continue
        parent, hierarchy, visited = ref, [], set()
        storey = ""
        while parent in data and parent not in visited:
            visited.add(parent)
            pk, pv = data[parent]
            if len(pv) > 2 and pk in ("IFCSITE", "IFCBUILDING", "IFCBUILDINGSTOREY"):
                hierarchy.append(label(pv[2]))
                if pk == "IFCBUILDINGSTOREY":
                    storey = label(pv[2])
            parent = parents.get(parent)
        placement = vals[5] if len(vals) > 5 else "$"
        point = origin(placement) if placement.startswith("#") else None
        row = dict(
            id=ref,
            ifc_class=kind,
            guid=label(vals[0]),
            name=label(vals[2]),
            storey=storey,
            hierarchy=hierarchy[::-1],
            placement=point,
            space="model",
            properties=properties[ref],
            meters_per_unit=factor,
            units="project units",
        )
        need_mesh = ref in args.get("_geometry_ids", ())
        need_bounds = args.get("region") and _matches_attributes(row, args)
        if model is not None and (need_mesh or need_bounds):
            try:
                import ifcopenshell.geom as geom

                settings = geom.settings()
                settings.set("use-world-coords", True)
                shape = geom.create_shape(settings, model.by_id(int(ref[1:])))
                verts = shape.geometry.verts
                axes = [verts[i::3] for i in range(3)]
                row["bbox_m"] = [min(a) for a in axes] + [max(a) for a in axes]
                if need_mesh:
                    row["_mesh"] = (list(zip(*axes)), list(zip(*[iter(shape.geometry.faces)] * 3)))
            except (RuntimeError, ValueError, ImportError, AttributeError):
                pass
        yield row


def geometry(path, args):
    ext = path.suffix.lower()
    if ext == ".dxf":
        return dxf_entities(path)
    if ext == ".ifc":
        return ifc_entities(path, args)
    if ext == ".pdf":
        return pdf_entities(path, args)
    raise ValueError("entities require PDF, DXF or IFC")


def entities(path, args):
    region = args.get("region")
    missing_boxes = 0

    def filtered():
        nonlocal missing_boxes
        for row in geometry(path, args):
            if not _matches_attributes(row, args):
                continue
            if args.get("query") and args["query"].casefold() not in compact(row).casefold():
                continue
            if region:
                box = row.get("bbox") or row.get("bbox_m")
                if not box:
                    if path.suffix.lower() == ".ifc":
                        missing_boxes += 1
                    continue
                # Project [xmin,ymin,zmin,xmax,ymax,zmax] onto the XY region.
                hi = len(box) // 2
                if any(box[i] > region[i + 2] or region[i] > box[hi + i] for i in (0, 1)):
                    continue
            # Curves have a concise analytic representation; view retains the tessellation.
            if row.get("kind") in ("ARC", "CIRCLE") and len(row.get("points", [])) > 3:
                row["endpoints"] = [row["points"][0], row["points"][-1]]
                del row["points"]
            yield row

    result = page(filtered(), args, "entities")
    if missing_boxes:
        return unknown("region filter unavailable: IFC entities have no computed bounding boxes",
                       missing_boxes=missing_boxes, **result)
    return result


def point_segment(p, a, b):
    direction = [y - x for x, y in zip(a, b)]
    norm = sum(x * x for x in direction)
    t = max(0, min(1, sum((v - x) * d for v, x, d in zip(p, a, direction)) / norm)) if norm else 0
    return tuple(x + t * d for x, d in zip(a, direction))


def segments(p, q, a, b):
    ux, uy = q[0] - p[0], q[1] - p[1]
    vx, vy = b[0] - a[0], b[1] - a[1]
    det = ux * vy - uy * vx
    if det:
        x, y = a[0] - p[0], a[1] - p[1]
        t, u = (x * vy - y * vx) / det, (x * uy - y * ux) / det
        if 0 <= t <= 1 and 0 <= u <= 1:
            pt = (p[0] + t * ux, p[1] + t * uy)
            return pt, pt
    return min(
        [(v, point_segment(v, a, b)) for v in (p, q)]
        + [(point_segment(v, p, q), v) for v in (a, b)],
        key=lambda pair: math.dist(*pair),
    )


def circle_segment(center, radius, a, b):
    near = point_segment(center, a, b)
    far = max((a, b), key=lambda p: math.dist(p, center))
    d = math.dist(center, near)
    if d <= radius <= math.dist(center, far):
        dx, dy = far[0] - near[0], far[1] - near[1]
        fx, fy = near[0] - center[0], near[1] - center[1]
        length = dx * dx + dy * dy
        dot = dx * fx + dy * fy
        t = (
            (math.sqrt(max(0, dot * dot - length * (fx * fx + fy * fy - radius * radius))) - dot)
            / length
            if length
            else 0
        )
        pt = near[0] + t * dx, near[1] + t * dy
        return pt, pt
    pt = near if d > radius else far
    d = math.dist(pt, center)
    unit = [(v - x) / d for x, v in zip(center, pt)] if d else [1, 0]
    return tuple(x + radius * u for x, u in zip(center, unit)), pt


def witnesses(a, b):
    def edges(row):
        pts = row["points"]
        return list(zip(pts, pts[1:])) or [(pts[0], pts[0])]

    if "radius" in a and "radius" in b:
        raise ValueError("circle-to-circle measurement unavailable")
    if "radius" in b:
        return witnesses(b, a)[::-1]
    if "radius" in a:
        pairs = (circle_segment(a["center"], a["radius"], p, q) for p, q in edges(b))
    elif len(a["points"][0]) == 3 or len(b["points"][0]) == 3:
        if len(a["points"]) != 1 or len(b["points"]) != 1:
            raise ValueError("expected 3D point selectors")
        return a["points"][0], b["points"][0]
    else:
        pairs = (segments(p, q, r, s) for p, q in edges(a) for r, s in edges(b))
    return min(pairs, key=lambda pair: math.dist(*pair))


def _inside_polygon(point, polygon):
    """Even-odd ray crossing for a closed ring. Witnesses handle boundary contact."""
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _closed_polygon(row):
    points = row["points"]
    return (row.get("kind") in ("LWPOLYLINE", "POLYLINE")
            and len(points) >= 4 and points[0] == points[-1])


def measure(path, args):
    a, b = args["a"], args["b"]
    wanted = set(str(k) for k in [*a, *b])
    by_id, common = {}, {}
    children = defaultdict(list)
    if path.suffix.lower() == ".pdf":
        import fitz

        with fitz.open(path) as doc:
            rect = doc[int(args.get("page", 1)) - 1].rect
            common = dict(units="pt", space="display", page_size=[rect.width, rect.height])
    for e in geometry(path, {**args, "_geometry_ids": wanted}):
        if not common:
            common = {
                k: e[k]
                for k in ("units", "meters_per_unit", "space", "layout", "page_size")
                if k in e
            }
        if e["id"] in wanted:
            by_id[e["id"]] = e
        if path.suffix.lower() == ".dxf" and "/" in e["id"]:
            parent = e["id"].rsplit("/", 1)[0]
            if parent in wanted or parent in children:
                children[parent].append(e)
                if e["kind"] == "INSERT":
                    children[e["id"]] = []

    def select(k):
        if str(k) in by_id:
            return by_id[str(k)]
        point = json.loads(k) if isinstance(k, str) else k
        if (
            not isinstance(point, list)
            or len(point) not in (2, 3)
            or not all(type(v) in (float, int) and math.isfinite(v) for v in point)
        ):
            raise ValueError("unknown entity or invalid coordinates")
        return dict(common, id=str(k), points=[point], explicit=True)

    class UnexpandedInsert(ValueError):
        pass

    def expand(entity):
        if entity.get("kind") != "INSERT":
            yield entity
            return
        members = children[entity["id"]]
        if not members or len(members) != entity.get("child_count"):
            raise UnexpandedInsert
        for child in members:
            if child.get("approximate") or child["kind"] not in {
                "LINE", "LWPOLYLINE", "POLYLINE", "CIRCLE", "POINT", "INSERT"
            }:
                raise UnexpandedInsert
            yield from expand(child)

    relation = args.get("relation", "distance")
    best, best_key = None, None
    try:
        a_entities = [(k, e) for k in a for e in expand(select(k))]
        b_entities = [(k, e) for k in b for e in expand(select(k))]
    except UnexpandedInsert:
        return unknown("unexpanded block INSERT")
    for (ek, e), (fk, f) in product(a_entities, b_entities):
        if e.get("explicit") and not f.get("explicit"):
            e = dict(e, space=f.get("space"), layout=f.get("layout"))
        if f.get("explicit") and not e.get("explicit"):
            f = dict(f, space=e.get("space"), layout=e.get("layout"))
        if (e.get("space"), e.get("layout")) != (f.get("space"), f.get("layout")):
            return unknown("incompatible drawing spaces")
        if e.get("approximate") or f.get("approximate"):
            return unknown("exact curve/3D transform unavailable")
        factor = e.get("meters_per_unit")
        unit = e.get("units", "unknown")
        extra = {}
        if path.suffix.lower() == ".pdf":
            w, h = e["page_size"]

            def points(row):
                if not row.get("points"):
                    raise ValueError("select vector IDs or normalized display coordinates")
                return dict(points=[(x * w, y * h) for x, y in row["points"]])

            pa, pb = witnesses(points(e), points(f))
            extra["normalized_distance"] = math.hypot((pa[0] - pb[0]) / w, (pa[1] - pb[1]) / h)
            factor = args.get("scale")  # metres per displayed PDF point
        elif path.suffix.lower() == ".ifc":
            if "bbox_m" in e and "bbox_m" in f:
                left, right = e["bbox_m"], f["bbox_m"]
                pa = [max(left[i], min(right[i], left[i + 3])) for i in range(3)]
                pb = [max(right[i], min(pa[i], right[i + 3])) for i in range(3)]
                extra["bbox_only"], factor, unit = True, 1.0, "m"
                if relation in ("clearance", "clash"):
                    try:
                        import trimesh
                        cm = trimesh.collision.CollisionManager()
                        cm.add_object("a", trimesh.Trimesh(*e["_mesh"], process=False))
                        mesh = trimesh.Trimesh(*f["_mesh"], process=False)
                        dist, detail = cm.min_distance_single(mesh, return_data=True)
                        if dist >= 0:
                            pa, pb = list(detail.point("a")), list(detail.point("__external"))
                            extra.update(
                                bbox_only=False, intersects=cm.in_collision_single(mesh)
                            )
                    except (ImportError, ValueError, RuntimeError, KeyError, AttributeError):
                        extra["warnings"] = ["exact collision kernel unavailable"]
            else:
                pa = e.get("placement") or (e.get("points") or [None])[0]
                pb = f.get("placement") or (f.get("points") or [None])[0]
                if pa is None or pb is None:
                    return unknown("IFC geometry and placement unavailable", bbox_only=True)
                extra.update(bbox_only=True, basis="placement origins")
        else:
            pa, pb = witnesses(e, f)
            if _closed_polygon(e) and _closed_polygon(f):
                # Intersecting edges already share a witness. For disjoint edges
                # a single interior vertex suffices to establish containment.
                if _inside_polygon(e["points"][0], f["points"]):
                    pa = pb = e["points"][0]
                elif _inside_polygon(f["points"][0], e["points"]):
                    pa = pb = f["points"][0]
                if pa == pb:
                    extra["contained"] = True
        distance = math.dist(pa, pb)
        meters = distance * factor if factor and factor > 0 else None
        if extra.get("contained"):
            meters = 0.0  # Zero separation is independent of the drawing's unit scale.
        comparison = meters if meters is not None else distance
        status = "OK"
        if extra.get("bbox_only") or extra.get("basis") == "placement origins":
            extra["note"] = "Approximate measurement only. Physical overlap/clearance is unverified."
            status = "UNKNOWN"
        elif extra.get("contained") and (relation in ("clearance", "clash") or "threshold_m" in args):
            status = "VIOLATION"
        elif meters is None:
            status = "UNKNOWN"
        elif (
            meters < args.get("threshold_m", 0)
            or relation == "clash"
            and (distance == 0 or extra.get("intersects"))
        ):
            status = "VIOLATION"
        severity = {"OK": 0, "UNKNOWN": 1, "VIOLATION": 2}[status]
        key = (comparison, -severity, 0 if extra.get("contained") else 1)
        if best is None or key < best_key:
            best_key = key
            best = dict(
                a=ek,
                b=fk,
                min_distance=distance,
                distance_m=meters,
                units=unit,
                space=e.get("space"),
                closest_point_a=pa,
                closest_point_b=pb,
                status=status,
                **extra,
            )
    return best or unknown("empty selector set")


def _delta_ok(deltas, args):
    """Check the signed change of every watched cell against the same specification."""
    target = args.get("expected_delta")
    low, high = args.get("min_delta", -math.inf), args.get("max_delta", math.inf)
    tol = args.get("delta_tol", 0.01)
    if low > high or tol < 0:
        raise ValueError("invalid delta bounds or tolerance")
    if not deltas or any(d is None or not math.isfinite(d) for d in deltas.values()):
        return None
    return all(
        low <= d <= high and (target is None or math.isclose(d, target, rel_tol=tol, abs_tol=1e-6))
        for d in deltas.values()
    )


def recalc(path, args, scratch):
    check_delta = any(k in args for k in ("expected_delta", "min_delta", "max_delta"))
    if check_delta and not (args.get("set") and args.get("watch")):
        return unknown("delta checks require set and watch", propagation_ok=None, delta_ok=None)
    soffice = shutil.which("soffice")
    if not soffice:
        return unknown("soffice_not_available: cannot execute live formula recalculation")
    if args.get("set") and not available("openpyxl"):
        return unknown("openpyxl unavailable for perturbation")
    with zipfile.ZipFile(path) as z:
        if any(n.startswith("xl/externalLinks/") for n in z.namelist()):
            return unknown("external workbook links cannot be verified offline")
        names = list(sheet_paths(z))
    watch = args.get("watch", [])
    watched = {sheet_cell(w, names[0]) for w in watch}

    def snapshot(file):
        values, formulas, errors = {}, {}, []
        for s, addr, formula, v in workbook_cells(file):
            key = (s, addr)
            if formula is not None:
                formulas[key] = formula
            if ERROR.search(str(formula)) or ERROR.search(str(v)):
                errors.append(f"{s}!{addr}")
            if key in watched:
                values[key] = v
        return {w: values.get(sheet_cell(w, names[0])) for w in watch}, formulas, errors

    with tempfile.TemporaryDirectory(prefix="recalc_", dir=scratch) as folder:
        root = Path(folder)

        def run(version, changes):
            base = root / version
            base.mkdir()
            src = base / path.name
            shutil.copyfile(path, src)
            if changes:
                import openpyxl

                with src.open("rb") as inp:
                    wb = openpyxl.load_workbook(inp, keep_vba=src.suffix.lower() == ".xlsm")
                try:
                    for change in changes:
                        s, addr = sheet_cell(change["cell"], names[0])
                        wb[s][addr] = change["value"]
                    wb.save(src)
                finally:
                    wb.close()
            out = base / "output"
            out.mkdir()
            proc = subprocess.run(
                [
                    soffice,
                    "-env:UserInstallation=" + (base / "profile").as_uri(),
                    "--headless",
                    "--convert-to",
                    "xlsx",
                    "--outdir",
                    str(out),
                    str(src),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=90,
            )
            dest = out / (src.stem + ".xlsx")
            if proc.returncode or not dest.is_file():
                raise ValueError("soffice produced no recalculated workbook")
            with zipfile.ZipFile(dest) as z:
                if list(sheet_paths(z)) != names:
                    raise ValueError("sheet structure changed during recalculation")
            return snapshot(dest)

        _, original, original_errors = snapshot(path)
        baseline, formulas, errors = run("baseline", [])
        errors = set(errors + original_errors)
        if original.keys() != formulas.keys():
            return unknown("formula locations changed during baseline conversion")
        result = dict(baseline=baseline)
        missing = any(v is None for v in baseline.values())
        failed = False
        if changes := args.get("set"):
            perturbed, after, new_errors = run("perturbed", changes)
            set_cells = {sheet_cell(c["cell"], names[0]) for c in changes}
            expected = formulas.keys() - set_cells
            if expected != after.keys():
                return unknown("formula locations changed during perturbation")
            errors.update(new_errors)
            delta, changed = {}, {}
            non_formula_watch = []
            for w, v in baseline.items():
                key = sheet_cell(w, names[0])
                if key in set_cells or key not in after:
                    non_formula_watch.append(w)
                new = perturbed[w]
                changed[w] = v != new
                delta[w] = (
                    new - v if type(v) in (int, float) and type(new) in (int, float) else None
                )
                missing |= new is None
            if non_formula_watch:
                propagation_ok = False
            else:
                propagation_ok = all(changed.values()) and bool(watch) if not missing else None
            delta_ok = _delta_ok(delta, args) if check_delta else None
            result.update(
                perturbed=perturbed,
                delta=delta,
                changed=bool(propagation_ok),
                changed_cells=changed,
                propagation_ok=propagation_ok,
                delta_ok=delta_ok,
            )
            if non_formula_watch:
                result["non_formula_watch"] = non_formula_watch
            failed = propagation_ok is False or delta_ok is False
            missing |= not watch or (check_delta and delta_ok is None)
        # Unsupported functions and unresolved external data are not a live verification.
        unsupported = any(
            "_xlfn." in f.lower() or "_xludf." in f.lower() for f in original.values()
        )
        status = "OK"
        if errors or failed:
            status = "FAIL"
        if unsupported or (missing and not errors):
            status = "UNKNOWN"
        if len(compact(result).encode()) > PAGE_BYTES - 1024 or args.get("cursor"):

            def observations():
                for w in watch:
                    yield {"cell": w, **{k: v[w] for k, v in result.items() if isinstance(v, dict)}}

            result = {
                **page(observations(), args, "observations"),
                **{k: v for k, v in result.items() if not isinstance(v, dict)},
            }
        return dict(status=status, formula_errors=sorted(errors)[:30], **result)


def view(path, args, scratch):
    n = int(args.get("page", 1))
    px = max(256, min(1600, int(args.get("max_px", 1400))))
    ids = args.get("ids", [])
    box = args.get("box", [0, 0, 1, 1])
    if not (len(box) == 4 and 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        return unknown("expected normalized display box")
    ext = path.suffix.lower()
    overlays, warnings = {}, []
    from uuid import uuid4

    dest = scratch / f"view_{uuid4().hex}.png"
    if ext == ".pdf" and available("fitz"):
        import fitz

        if n < 1:
            return unknown("page starts at 1")
        with fitz.open(path) as doc:
            pg = doc[n - 1]
            w, h = pg.rect.width, pg.rect.height
            clip = fitz.Rect(box[0] * w, box[1] * h, box[2] * w, box[3] * h)
            zoom = px / max(clip.width, clip.height)
            pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip, alpha=False)
            if not available("PIL"):
                pix.save(dest)
                return dict(
                    path=str(dest),
                    width=pix.width,
                    height=pix.height,
                    box=box,
                    page=n,
                    warnings=["PIL unavailable for overlays"] if ids else [],
                )
            from PIL import Image

            im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        if ids:
            overlays = {e["id"]: e["bbox"] for e in pdf_entities(path, args) if e["id"] in ids}
    elif ext == ".dxf":
        rows = list(dxf_entities(path))
        if not rows:
            return unknown("empty DXF")
        extent = bounds([p for row in rows for p in row["points"]])
        dx = max(1e-9, extent[2] - extent[0])
        dy = max(1e-9, extent[3] - extent[1])

        def normalized(p):
            return ((p[0] - extent[0]) / dx, (extent[3] - p[1]) / dy)

        w, h = dx * (box[2] - box[0]), dy * (box[3] - box[1])
        if not available("PIL"):
            from matplotlib.backends.backend_agg import FigureCanvasAgg
            from matplotlib.figure import Figure

            width, height = max(1, round(px * w / max(w, h))), max(1, round(px * h / max(w, h)))
            figure = Figure(figsize=(width / 100, height / 100), dpi=100)
            canvas = FigureCanvasAgg(figure)
            axes = figure.add_axes([0, 0, 1, 1], xlim=(box[0], box[2]), ylim=(box[3], box[1]))
            axes.set_axis_off()
            for row in rows:
                pts = [normalized(p) for p in row["points"]]
                key = row["id"]
                axes.plot(*zip(*pts), color="red" if key in ids else "black", linewidth=1)
                if key in ids:
                    overlays[key] = bounds(pts)
                    axes.annotate(key, pts[0], color="red")
            canvas.print_png(dest)
            return dict(
                path=str(dest), width=width, height=height, overlays=list(overlays), box=box
            )
        from PIL import Image, ImageDraw

        im = Image.new(
            "RGB", (max(1, round(px * w / max(w, h))), max(1, round(px * h / max(w, h)))), "white"
        )
        draw = ImageDraw.Draw(im)
        for row in rows:
            pts = list(map(normalized, row["points"]))
            line = [
                (
                    (x - box[0]) / (box[2] - box[0]) * (im.width - 1),
                    (y - box[1]) / (box[3] - box[1]) * (im.height - 1),
                )
                for x, y in pts
            ]
            if len(line) > 1:
                draw.line(line, fill="black", width=2)
            else:
                draw.point(line[0], fill="black")
            if row["id"] in ids:
                overlays[row["id"]] = bounds(pts)
    else:
        from PIL import Image, ImageOps

        with contextlib.ExitStack() as stack:
            if ext == ".pdf":
                tool = shutil.which("pdftoppm")
                if not tool or n < 1:
                    return unknown("PDF renderer unavailable or invalid page")
                tmp = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=scratch))) / "p"
                subprocess.run(
                    [
                        tool,
                        "-f",
                        str(n),
                        "-l",
                        str(n),
                        "-singlefile",
                        "-scale-to",
                        str(min(6400, int(px / min(box[2] - box[0], box[3] - box[1])))),
                        "-png",
                        str(path),
                        str(tmp),
                    ],
                    check=True,
                    capture_output=True,
                    timeout=60,
                )
                path = tmp.with_suffix(".png")
            elif ext not in (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"):
                return unknown("unsupported rendering format")
            if ext != ".pdf" and "image" in ids:
                overlays["image"] = [0, 0, 1, 1]
            src = ImageOps.exif_transpose(stack.enter_context(Image.open(path)))
            w, h = src.size
            crop = (
                math.floor(box[0] * w),
                math.floor(box[1] * h),
                math.ceil(box[2] * w),
                math.ceil(box[3] * h),
            )
            im = src.crop(crop).convert("RGB")
    from PIL import Image, ImageDraw

    im.thumbnail((px, px), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(im)
    for i, key in enumerate(ids, 1):
        if key not in overlays:
            warnings.append(f"unknown overlay ID: {str(key)[:50]}")
            continue
        x, y, X, Y = overlays[key]
        rect = [
            (x - box[0]) / (box[2] - box[0]) * (im.width - 1),
            (y - box[1]) / (box[3] - box[1]) * (im.height - 1),
            (X - box[0]) / (box[2] - box[0]) * (im.width - 1),
            (Y - box[1]) / (box[3] - box[1]) * (im.height - 1),
        ]
        color = "red" if i % 2 else "blue"
        draw.rectangle(rect, outline=color, width=2)
        draw.text(
            (max(0, rect[0]), max(0, rect[1])),
            f"{i} {key}",
            fill=color,
            stroke_width=1,
            stroke_fill="white",
        )
    im.save(dest)
    return dict(
        path=str(dest),
        width=im.width,
        height=im.height,
        page=n,
        box=box,
        overlays=list(overlays),
        warnings=warnings[:10],
    )


def inspect(cmd, args, scratch, workdir):
    scratch = Path(scratch).resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        op = "view" if cmd == "view" else args["op"]
        if op == "inventory":
            return inventory(args, scratch, workdir)
        if op == "find":
            if (
                not args.get("ref")
                and not args.get("refs")
                and not (scratch / "index.json").exists()
            ):
                inventory({}, scratch, workdir)
            return find(args, scratch)
        with source(args["ref"], scratch) as path:
            if op in ("entities", "measure", "cells"):
                return {"entities": entities, "measure": measure, "cells": cells}[op](path, args)
            if op in ("recalc", "view"):
                return {"recalc": recalc, "view": view}[op](path, args, scratch)
            return unknown("unknown operation")
    except Exception as exc:
        return unknown(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    command, scratch_dir, request = sys.argv[1:4]
    with contextlib.redirect_stdout(sys.stderr):
        result = inspect(command, json.loads(request), scratch_dir, os.getcwd())
    print(compact(result))
