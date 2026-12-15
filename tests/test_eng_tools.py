"""Offline synthetic fixtures exercise both optional engines and the stdlib path."""

import contextlib
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import Mock, patch

import eng_tools as eng

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def make_book(path, broken=False):
    """Build a valid workbook with known cached values without depending on openpyxl."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(
            "[Content_Types].xml",
            """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>""",
        )

        def rel(target, kind):
            return (
                f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f'<Relationship Id="rId1" Type="{REL}/{kind}" Target="{target}"/></Relationships>'
            )

        z.writestr("_rels/.rels", rel("xl/workbook.xml", "officeDocument"))
        z.writestr("xl/_rels/workbook.xml.rels", rel("worksheets/sheet1.xml", "worksheet"))
        z.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{NS}" xmlns:r="{REL}"><sheets>'
            '<sheet name="Design" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        err = '<c r="D2" t="e"><f>#REF!</f><v>#REF!</v></c>' if broken else ""
        z.writestr(
            "xl/worksheets/sheet1.xml",
            f"""<worksheet xmlns="{NS}"><sheetData>
<row r="1"><c r="A1" t="inlineStr"><is><t>Required height</t></is></c><c r="B1"><v>4</v></c></row>
<row r="2"><c r="A2" t="inlineStr"><is><t>Total</t></is></c><c r="B2"><f>B1*2</f><v>8</v></c>
<c r="C2"><v>17</v></c>{err}</row></sheetData></worksheet>""",
        )


def dxf(path):
    def entity(kind, *pairs):
        return [(0, kind), *pairs]

    parts = [
        entity("SECTION", (2, "HEADER"), (9, "$INSUNITS"), (70, 6)),
        entity("ENDSEC"),
        entity("SECTION", (2, "BLOCKS")),
        entity("BLOCK", (2, "GRID"), (10, 1), (20, 0)),
        entity("LINE", (5, "12"), (10, 1), (20, 0), (11, 3), (21, 0)),
        entity("ENDBLK"),
        entity("ENDSEC"),
        entity("SECTION", (2, "ENTITIES")),
        entity(
            "INSERT",
            (5, "AB"),
            (8, "FRAME"),
            (2, "GRID"),
            (10, 10),
            (20, 5),
            (41, 2),
            (42, 2),
            (50, 90),
        ),
        entity("LINE", (5, "L"), (8, "SITE"), (10, 8), (20, 10), (11, 12), (21, 10)),
        entity("LINE", (5, "X"), (10, 10), (20, 8), (11, 10), (21, 14)),
        entity("CIRCLE", (5, "C"), (10, 0), (20, 0), (40, 3)),
        entity("ENDSEC"),
        entity("EOF"),
    ]
    path.write_text("".join(f"{c}\n{v}\n" for part in parts for c, v in part))


class Tools(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = pathlib.Path(td.name)
        self.scratch = self.root / "scratch"
        self.book = self.root / "calc.xlsx"
        make_book(self.book, broken=True)

    def call(self, op, **args):
        return eng.inspect(
            "view" if op == "view" else "inspect", {"op": op, **args}, self.scratch, self.root
        )

    def test_inventory_members_stable_refs_and_cursors(self):
        zpath = self.root / "package.zip"
        with zipfile.ZipFile(zpath, "w") as z:
            z.write(self.book, "review/calc.xlsx")
        hidden = self.root / ".ignored"
        hidden.mkdir()
        (hidden / "noise").touch()
        args = {"roots": [str(self.root), str(self.root)], "limit": 1}
        result = self.call("inventory", **args)
        self.assertEqual(result["total"], 3)
        self.assertIn("soffice", result["capabilities"])
        rows = result["files"][:]
        while result["next_cursor"]:
            result = self.call("inventory", cursor=result["next_cursor"], **args)
            rows += result["files"]
        self.assertEqual(rows[0]["sheets"], ["Design"])
        member = next(r for r in rows if "::" in r["ref"])
        (self.root / "aaa.txt").touch()
        self.call("inventory", **args)
        detail = self.call("cells", ref=member["ref"], range="Design!B2")
        self.assertEqual(detail["cells"][0]["formula"], "=B1*2")
        self.assertEqual(detail["cells"][0]["cached_value"], 8)

    def test_inventory_skips_unreadable_roots(self):
        orig_exists = pathlib.Path.exists

        def guarded_exists(p):
            if str(p) == "/app/files":
                raise PermissionError(13, "Permission denied", str(p))
            return orig_exists(p)

        with unittest.mock.patch.object(pathlib.Path, "exists", autospec=True, side_effect=guarded_exists):
            result = self.call("inventory")
        self.assertGreaterEqual(result["total"], 1)
        self.assertTrue(any(row["path"].endswith("calc.xlsx") for row in result["files"]))
        self.assertNotIn("warnings", result)
        with unittest.mock.patch.object(pathlib.Path, "exists", autospec=True, side_effect=guarded_exists):
            explicit = self.call("inventory", roots=["/app/files", str(self.root)])
        self.assertIn("warnings", explicit)
        self.assertTrue(any("Permission denied" in w for w in explicit["warnings"]))

    def test_find_office_tables_footnotes_and_pagination(self):
        doc = self.root / "guide.docx"

        def para(s):
            return f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>"

        with zipfile.ZipFile(doc, "w") as z:
            z.writestr(
                "word/document.xml",
                '<w:document xmlns:w="urn:word"><w:body>'
                + para("Issued schedule")
                + "<w:tbl><w:tr><w:tc>"
                + para("Height")
                + "</w:tc></w:tr><w:tr><w:tc>"
                + para("Minimum 6 m")
                + "</w:tc></w:tr></w:tbl>"
                + para("Except for gate 2")
                + "</w:body></w:document>",
            )
        plain = self.root / "notes.txt"
        plain.write_text("Gate must stay open.\nNo parking unless approved.\n")
        refs = list(map(str, [doc, self.book, plain]))
        rows = self.call("find", refs=refs, kind="clause", limit=2)
        self.assertGreaterEqual(rows["total_matches"], 5)
        seen = rows["matches"]
        while rows["next_cursor"]:
            rows = self.call("find", refs=refs, kind="clause", limit=2, cursor=rows["next_cursor"])
            seen += rows["matches"]
        self.assertEqual({r["ref"] for r in seen}, set(refs))
        table = self.call("find", ref=str(doc), kind="table", query="gate")["matches"][0]
        self.assertIn("Height", table["header"])
        self.assertEqual(table["footnote"], "Except for gate 2")
        self.assertIn("schedule", table["caption"])
        self.assertEqual(
            self.call("find", ref=str(self.book), query="height")["matches"][0]["cell"], "A1"
        )

    def test_docx_parts_citations_and_corruption(self):
        doc = self.root / "clauses.docx"
        with zipfile.ZipFile(doc, "w") as z:
            ns = 'xmlns:w="urn:word"'
            p = "<w:p><w:r><w:t>Gate must close.</w:t></w:r></w:p>"
            z.writestr("word/document.xml", f"<w:document {ns}><w:body>{p}</w:body></w:document>")
            for part in ("header1", "footer2", "footer"):
                z.writestr(f"word/{part}.xml", f"<w:part {ns}>{p}</w:part>")
            for kind, number in (("footnote", 3), ("endnote", 1)):
                z.writestr(f"word/{kind}s.xml", f'<w:{kind}s {ns}><w:{kind} w:id="{number}">'
                           f'{p}</w:{kind}></w:{kind}s>')
            z.writestr("word/header9.xml", "<broken>")
        args = dict(ref=str(doc), kind="clause", limit=1)
        rows, cursor = [], "0"
        with patch.object(eng, "docx_records", wraps=eng.docx_records) as extract:
            while cursor:
                page = self.call("find", cursor=cursor, **args)
                rows.extend(page["matches"])
                self.assertIn("word/header9.xml", " ".join(page["warnings"]))
                cursor = page["next_cursor"]
            self.assertEqual(extract.call_count, 1)
        self.assertCountEqual([r["citation"] for r in rows],
                              ["document", "header1", "footer2", "footer", "footnote:3", "endnote:1"])

    def test_cache_identity_and_archive_member_pagination(self):
        package = self.root / "notes.zip"
        def write_member(text):
            with zipfile.ZipFile(package, "w") as z:
                z.writestr("memo.txt", text)
        write_member("alpha\nbeta\n")
        args = dict(ref=str(package) + "::memo.txt", limit=1)
        def cli(**more):
            request = json.dumps(dict(op="find", **args, **more))
            return json.loads(subprocess.check_output(
                [sys.executable, eng.__file__, "inspect", str(self.scratch), request]))
        first = cli()
        with patch.object(eng, "text_records", side_effect=AssertionError("unexpected reparse")):
            second = self.call("find", cursor=first["next_cursor"], **args)
            self.assertEqual(second["matches"][0]["text"].strip(), "beta")
        stamp = package.stat().st_mtime_ns
        write_member("gamma\nbeta\n")
        os.utime(package, ns=(stamp + 2_000_000_000,) * 2)
        self.assertIn("gamma", cli()["matches"][0]["text"])
        stamp = package.stat().st_mtime_ns
        write_member("new size\nbeta\n")
        os.utime(package, ns=(stamp,) * 2)
        self.assertIn("new size", cli()["matches"][0]["text"])
        self.assertEqual(cli(kind="table")["total_matches"], 0)

    def test_bad_archives_and_members_do_not_end_clause_sweep(self):
        (self.root / "00-invalid.zip").write_bytes(b"invalid")
        with zipfile.ZipFile(self.root / "sources.zip", "w") as z:
            for i in range(10):
                z.writestr(f"bad{i}.docx", b"broken")
            z.writestr("good.txt", "All gates must close.")
        self.call("inventory", roots=[str(self.root)])
        cursor, warnings, rows = "0", [], []
        while cursor:
            page = self.call("find", cursor=cursor, kind="clause", query="gates")
            warnings.extend(page["warnings"])
            rows.extend(page["matches"])
            cursor = page["next_cursor"]
        self.assertEqual(len(rows), 1)
        self.assertIn("good.txt", rows[0]["ref"])
        for name in ["00-invalid.zip", *(f"bad{i}.docx" for i in range(10))]:
            self.assertIn(name, " ".join(warnings))

    def test_root_auto_inventory_walks_only_standard_existing_task_roots(self):
        roots = [pathlib.Path(p) for p in ("/app", "/filesystem", "/workspace", "/data")]
        self.scratch.mkdir()
        exists = pathlib.Path.exists
        def present(path):
            return path in roots[:3] if path in roots else exists(path)
        with patch.object(pathlib.Path, "exists", present), patch.object(eng.os, "walk", return_value=[]) as walk:
            eng.inventory({}, self.scratch, "/")
            self.assertCountEqual([c.args[0] for c in walk.call_args_list], roots[:3])
            walk.reset_mock()
            eng.inventory({"roots": [str(self.root)]}, self.scratch, "/")
            walk.assert_called_once_with(self.root.resolve())

    def test_cells_xml_and_optional_reader(self):
        for force_xml in (True, False):
            ctx = (
                patch.object(eng, "available", return_value=False)
                if force_xml
                else contextlib.nullcontext()
            )
            with ctx:
                result = self.call("cells", ref=str(self.book), range="Design!B2:D2")
            self.assertEqual([r["cell"] for r in result["cells"]], ["B2", "C2", "D2"])
            info = result["sheets"][0]
            self.assertEqual(info["formula_count"], 2)
            self.assertEqual(info["error_cells"], ["D2"])
            self.assertIn("C2", info["hardcoded_totals"])
            self.assertEqual((info["rows"], info["cols"]), (2, 4))

    def test_recalc_unavailable(self):
        digest = self.book.read_bytes()
        with patch.dict(os.environ, {"PATH": ""}):
            result = self.call("recalc", ref=str(self.book))
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertIn("soffice_not_available", result["warnings"][0])
        self.assertEqual(digest, self.book.read_bytes())

    def test_signed_delta_tolerances_and_ranges(self):
        for observed, check, expected in (
            ([10.09, 9.92], {"expected_delta": 10}, True),
            ([10, 10.2], {"expected_delta": 10}, False),
            ([-10.2], {"expected_delta": -10, "delta_tol": 0.03}, True),
            ([10], {"expected_delta": -10}, False),
            ([0.0000009], {"expected_delta": 0, "delta_tol": 0}, True),
            ([0.0000011], {"expected_delta": 0}, False),
            ([-3, 1], {"min_delta": -3, "max_delta": 1}, True),
            ([-4], {"min_delta": -3}, False),
            ([3], {"max_delta": 2}, False),
            ([None], {"expected_delta": 1}, None),
        ):
            with self.subTest(observed=observed, check=check):
                self.assertIs(eng._delta_ok(dict(enumerate(observed)), check), expected)
        result = self.call("recalc", ref=str(self.book), expected_delta=0)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertIsNone(result["delta_ok"])

    @unittest.skipUnless(
        shutil.which("soffice") and eng.available("openpyxl"), "live workbook engine unavailable"
    )
    def test_recalc_live_archive_and_no_propagation(self):
        probe = subprocess.run(["soffice", "--version"], capture_output=True, timeout=20)
        if probe.returncode:
            self.skipTest("soffice launcher has no working engine")
        make_book(self.book)
        zpath = self.root / "issue.zip"
        with zipfile.ZipFile(zpath, "w") as z:
            z.write(self.book, "priced/calc.xlsx")
        before = hashlib.sha256(zpath.read_bytes()).digest()
        for watch, checks, expected, propagated, delta_ok in (
            ("Design!B2", {}, "OK", True, None),
            ("Design!C2", {"expected_delta": 0}, "FAIL", False, True),
            ("Design!B2", {"expected_delta": 6}, "OK", True, True),
            ("Design!B2", {"expected_delta": 5}, "FAIL", True, False),
            ("Design!B2", {"min_delta": 6, "max_delta": 7, "cursor": "0"}, "OK", True, True),
        ):
            result = self.call(
                "recalc",
                ref=str(zpath) + "::priced/calc.xlsx",
                set=[dict(cell="Design!B1", value=7)],
                watch=[watch],
                **checks,
            )
            self.assertEqual(result["status"], expected, result)
            self.assertEqual(result["changed"], propagated)
            self.assertIs(result["propagation_ok"], propagated)
            self.assertIs(result["delta_ok"], delta_ok)
            if "cursor" in checks:
                self.assertEqual(result["observations"][0]["delta"], 6)
            elif propagated:
                self.assertEqual(
                    (result["baseline"][watch], result["perturbed"][watch], result["delta"][watch]),
                    (8, 14, 6),
                )
        self.assertEqual(before, hashlib.sha256(zpath.read_bytes()).digest())

    def test_dxf_block_coordinates_and_exact_measure(self):
        path = self.root / "layout.dxf"
        dxf(path)
        args = {"ref": str(path)}
        rows = self.call("entities", layer="FRAME", **args)["entities"]
        child = next(row for row in rows if row["kind"] == "LINE")
        self.assertEqual(child["points"][0], (10.0, 5.0))
        self.assertEqual(child["points"][1], (10.0, 9.0))
        for a, b, distance, status in (
            (child["id"], "L", 1, "VIOLATION"),
            ("[8,7]", child["id"], 2, "OK"),
            ("L", "X", 0, "VIOLATION"),
            ("[0,0]", "C", 3, "OK"),
            ("C", "[0,7]", 4, "OK"),
        ):
            result = self.call(
                "measure", a=[a], b=[b], relation="clearance", threshold_m=1.5, **args
            )
            self.assertEqual(result["status"], status, result)
            self.assertAlmostEqual(result["min_distance"], distance, delta=1e-6)
            self.assertEqual(result["units"], "m")
        with patch.object(eng, "available", return_value=False):
            self.assertEqual(self.call("entities", limit=1, **args)["next_cursor"], "1")

    def test_closed_dxf_polygons_containment_overlap_and_concavity(self):
        path = self.root / "footprints.dxf"

        def poly(handle, points, closed=True, legacy=False):
            kind = "POLYLINE" if legacy else "LWPOLYLINE"
            tags = [(0, kind), (5, handle), (70, int(closed))]
            for x, y in points:
                if legacy:
                    tags.append((0, "VERTEX"))
                tags.extend([(10, x), (20, y)])
            if legacy:
                tags.append((0, "SEQEND"))
            return "".join(f"{k}\n{v}\n" for k, v in tags)

        inner = [(1, 1), (2, 1), (2, 2), (1, 2)]
        path.write_text(
            "0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n6\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n"
            + poly("A", [(0, 0), (10, 0), (10, 3), (3, 3), (3, 10), (0, 10)])
            + poly("B", inner)
            + poly("C", [(5, 5), (6, 5), (6, 6), (5, 6)])
            + poly("D", [(-1, 1), (11, 1), (11, 2), (-1, 2)])
            + poly("E", inner, closed=False)
            + poly("F", inner, legacy=True)
            + "0\nENDSEC\n0\nEOF\n"
        )
        for a, b in (("A", "B"), ("B", "A"), ("A", "D"), ("F", "A")):
            for check in ({"relation": "clash"}, {"relation": "clearance"}, {"threshold_m": 0}):
                result = self.call("measure", ref=str(path), a=[a], b=[b], **check)
                self.assertEqual(result["status"], "VIOLATION", result)
                self.assertTrue(result["contained"])
                self.assertEqual(result["distance_m"], 0.0)
                self.assertEqual(result["closest_point_a"], result["closest_point_b"])
        for b, distance in (("C", 2), ("E", 1)):
            result = self.call("measure", ref=str(path), a=["A"], b=[b], relation="clash")
            self.assertEqual(result["status"], "OK", result)
            self.assertFalse(result.get("contained"))
            self.assertEqual(result["distance_m"], distance)

    def test_insert_uses_wcs_children_and_rejects_incomplete_blocks(self):
        path = self.root / "drawing.dxf"
        dxf(path)
        source = path.read_text()
        with patch.object(eng, "available", return_value=False):
            for a, b in (("AB", "L"), ("L", "AB")):
                result = self.call("measure", ref=str(path), a=[a], b=[b],
                                   relation="clearance", threshold_m=1.5)
                self.assertEqual(result["status"], "VIOLATION")
                self.assertAlmostEqual(result["distance_m"], 1.0)
            child_section = "0\nLINE\n5\n12\n10\n1\n20\n0\n11\n3\n21\n0\n"
            # The inner line is shifted into the outer block's local coordinates.
            nested = source.replace(child_section, "0\nINSERT\n5\n21\n2\nINNER\n10\n1\n20\n0\n")
            inner = ("0\nBLOCK\n2\nINNER\n10\n1\n20\n0\n" + child_section + "0\nENDBLK\n")
            path.write_text(nested.replace("0\nENDBLK\n", "0\nENDBLK\n" + inner, 1))
            result = self.call("measure", ref=str(path), a=["AB"], b=["L"])
            self.assertAlmostEqual(result["distance_m"], 1)
            for raw in (
                source.replace(child_section, ""),
                nested.replace("2\nINNER", "2\nGRID"),
                source.replace("2\nGRID", "2\nMISSING", 1),
                source.replace("0\nLINE\n5\n12", "0\nSPLINE\n5\n12"),
                source.replace("0\nENDBLK", "0\nSPLINE\n5\n77\n0\nENDBLK"),
                source.replace("0\nINSERT", "0\nINSERT\n70\n2"),
            ):
                path.write_text(raw)
                result = self.call("measure", ref=str(path), a=["L"], b=["AB"])
                self.assertEqual(result["status"], "UNKNOWN")
                self.assertIn("unexpanded block INSERT", str(result["warnings"]))
                self.assertNotIn("min_distance", result)

    def test_ifc_hierarchy_nested_placement_and_clearance(self):
        path = self.root / "site.ifc"
        path.write_text("""ISO-10303-21;
DATA;
#1=IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);
#2=IFCUNITASSIGNMENT((#1));
#3=IFCCARTESIANPOINT((1000.,0.,0.));
#4=IFCAXIS2PLACEMENT3D(#3,$,$);
#5=IFCLOCALPLACEMENT($,#4);
#6=IFCLOCALPLACEMENT(#5,#4);
#10=IFCBUILDINGSTOREY('floor',$,'Upper',$,$,#5,$,$,.ELEMENT.,0.);
#11=IFCWALL('wall-a',$,'West',$,$,#5,$,$,$);
#12=IFCWALL('wall-b',$,'East',$,$,#6,$,$,$);
#13=IFCRELCONTAINEDINSPATIALSTRUCTURE('rel',$,$,$,(#11,#12),#10);
#14=IFCPROPERTYSINGLEVALUE('Rating',$,IFCLABEL('High'),$);
#15=IFCPROPERTYSET('set',$,'Performance',$,(#14));
#16=IFCRELDEFINESBYPROPERTIES('props',$,$,$,(#11),#15);
ENDSEC;
END-ISO-10303-21;""")
        with patch.object(eng, "available", return_value=False):
            rows = self.call("entities", ref=str(path), ifc_class="IfcWall", storey="Upper")[
                "entities"
            ]
            self.assertEqual([r["guid"] for r in rows], ["wall-a", "wall-b"])
            self.assertIn("High", rows[0]["properties"]["Rating"])
            result = self.call("measure", ref=str(path), a=["#11"], b=["#12"], relation="clash")
            self.assertTrue(result["bbox_only"])
            self.assertEqual(result["distance_m"], 1)
            self.assertEqual(result["status"], "UNKNOWN")
            result = self.call("measure", ref=str(path), a=["#11"], b=["#12"])
            self.assertEqual(result["status"], "UNKNOWN")
            self.assertEqual(result["basis"], "placement origins")
            self.assertIn("unverified", result["note"])
            region = self.call("entities", ref=str(path), ifc_class="IfcWall", region=[-1, -1, 5, 5])
            self.assertEqual(region["status"], "UNKNOWN")
            self.assertEqual(region["missing_boxes"], 2)
            self.assertIn("IFC entities have no computed bounding boxes", region["warnings"][0])

    def test_ifc_region_projects_world_boxes_and_flags_partial_results(self):
        path = self.root / "site.ifc"
        path.touch()
        rows = [
            {"id": "#1", "bbox_m": [1, 1, -20, 5, 4, -10], "space": "model"},
            {"id": "#2", "bbox_m": [6, 6, 0, 8, 8, 10], "space": "model"},
            {"id": "#3", "bbox": [1, 1, 4, 4]},
        ]
        with patch.object(eng, "geometry", return_value=rows):
            result = self.call("entities", ref=str(path), region=[3, 3, 5, 5])
            self.assertEqual([r["id"] for r in result["entities"]], ["#1", "#3"])
            self.assertNotIn("warnings", result)
            measured = self.call("measure", ref=str(path), a=["#1"], b=["#2"])
            self.assertTrue(measured["bbox_only"])
            self.assertEqual(measured["status"], "UNKNOWN")
            rows.append({"id": "#4", "placement": [3, 3, 0]})
            result = self.call("entities", ref=str(path), region=[3, 3, 5, 5])
            self.assertEqual(result["status"], "UNKNOWN")
            self.assertEqual(result["missing_boxes"], 1)
            self.assertEqual(result["total"], 2)

    def test_ifc_region_requests_geometry_only_for_candidates(self):
        path = self.root / "site.ifc"
        path.write_text("""ISO-10303-21;
DATA;
#11=IFCWALL('wall-a',$,'West',$,$,$,$,$,$);
#12=IFCSLAB('floor-b',$,'East',$,$,$,$,$,$);
ENDSEC;
END-ISO-10303-21;""")
        engine = Mock()
        model = engine.open.return_value
        model.by_type.return_value = []
        shape = engine.geom.create_shape.return_value
        shape.geometry.verts = [1, 1, -20, 5, 4, -10]
        modules = {"ifcopenshell": engine, "ifcopenshell.util": engine.util,
                   "ifcopenshell.util.unit": engine.util.unit, "ifcopenshell.geom": engine.geom}
        with patch.dict(sys.modules, modules), patch.object(eng, "available", return_value=True):
            result = self.call("entities", ref=str(path), ifc_class="IfcWall", region=[3, 3, 5, 5])
        model.by_id.assert_called_once_with(11)
        engine.geom.settings.return_value.set.assert_called_once_with("use-world-coords", True)
        self.assertEqual(result["total"], 1, result)
        self.assertEqual(result["entities"][0]["bbox_m"], [1, 1, -20, 5, 4, -10])
        self.assertNotIn("_mesh", result["entities"][0])

    @unittest.skipUnless(eng.available("PIL"), "Pillow unavailable")
    def test_view_png_and_drawing(self):
        from PIL import Image

        path = self.root / "scan.png"
        Image.new("RGB", (1100, 600), "white").save(path)
        result = self.call("view", ref=str(path), box=[0, 0, 0.5, 0.5], max_px=9, ids=["image"])
        self.assertEqual(result["width"], 256)
        with Image.open(result["path"]) as im:
            self.assertLess(im.getpixel((0, 50))[1], 64)
        dxf(self.root / "a.dxf")
        result = self.call("view", ref=str(self.root / "a.dxf"), max_px=3000, ids=["AB/12"])
        self.assertEqual(max(result["width"], result["height"]), 1600)
        self.assertIn("AB/12", result["overlays"])

    @unittest.skipUnless(eng.available("fitz"), "PyMuPDF unavailable")
    def test_pdf_rotated_crop_vector_distance_and_blank_page(self):
        import fitz

        path = self.root / "drawing.pdf"
        with fitz.open() as doc:
            pg = doc.new_page(width=400, height=200)
            pg.insert_text((40, 45), "Minimum headroom")
            pg.draw_line((40, 80), (140, 80), color=(1, 0, 0), width=4)
            pg.set_rotation(90)
            doc.new_page()
            doc.save(path)
        result = self.call("find", ref=str(path), kind="clause")
        self.assertEqual(result["matches"][0]["page"], 1)
        self.assertIn("scanned_or_empty_text_pages: 2", str(result["warnings"]))
        rows = self.call("entities", ref=str(path), page=1)["entities"]
        line = next(r for r in rows if r["kind"] == "l")
        self.assertAlmostEqual(line["bbox"][0], 0.6)
        self.assertAlmostEqual(line["bbox"][1], 0.1)
        kwargs = dict(ref=str(path), a=["[0,0]"], b=["[0,0.25]"])
        self.assertEqual(self.call("measure", **kwargs)["status"], "UNKNOWN")
        self.assertAlmostEqual(self.call("measure", scale=0.01, **kwargs)["distance_m"], 1)
        crop = self.call(
            "view", ref=str(path), box=[0.5, 0, 0.7, 0.4], ids=[line["id"]], max_px=400
        )
        self.assertEqual(max(crop["width"], crop["height"]), 400)
        from PIL import Image

        with Image.open(crop["path"]) as im:
            self.assertGreater(
                sum(1 for r, g, b in im.convert("RGB").getdata() if r > 180 and g < 100), 50
            )

    @unittest.skipUnless(eng.available("fitz"), "PDF generator unavailable")
    def test_pdf_table_caption_and_footnote(self):
        import fitz

        path = self.root / "schedule.pdf"
        with fitz.open() as doc:
            pg = doc.new_page(width=300, height=180)
            pg.insert_text((22, 25), "Issued clearance schedule")
            for x in (20, 145, 270):
                pg.draw_line((x, 40), (x, 100))
            for y in (40, 70, 100):
                pg.draw_line((20, y), (270, y))
            for pos, value in (
                ((25, 60), "Item"),
                ((150, 60), "Minimum"),
                ((25, 90), "Valve"),
                ((150, 90), "6 m"),
                ((22, 124), "Except for the service gate"),
            ):
                pg.insert_text(pos, value)
            doc.save(path)
        rows = self.call("find", ref=str(path), kind="table", query="service gate")
        self.assertEqual(rows["total_matches"], 1, rows)
        row = rows["matches"][0]
        self.assertIn("Issued clearance schedule", row["caption"])
        self.assertIn("Minimum", row["header"])
        self.assertIn("Valve", row["text"])
        self.assertEqual(row["page"], 1)

    def test_unknown_units_and_incomplete_dxf_geometry(self):
        path = self.root / "uncalibrated.dxf"
        dxf(path)
        raw = path.read_text().replace("$INSUNITS\n70\n6", "$INSUNITS\n70\n0")
        path.write_text(raw)
        result = self.call("measure", ref=str(path), a=["L"], b=["X"])
        self.assertEqual((result["status"], result["distance_m"]), ("UNKNOWN", None))
        path.write_text(raw.replace("21\n10\n0\nLINE", "0\nLINE"))
        result = self.call("measure", ref=str(path), a=["L"], b=["X"])
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertIn("warnings", result)

    def test_large_file_and_cli_bounded(self):
        path = self.root / "long.txt"
        with path.open("w") as f:
            for _ in range(12000):
                f.write("a" * 1000 + "\n")
            f.write("The final valve must remain open.\n")
        request = json.dumps(dict(op="find", ref=str(path), query="valve", kind="clause"))
        proc = subprocess.run(
            [sys.executable, eng.__file__, "inspect", str(self.scratch), request],
            capture_output=True,
            check=True,
        )
        self.assertGreater(path.stat().st_size, 10_000_000)
        self.assertLess(len(proc.stdout), eng.PAGE_BYTES)
        self.assertEqual(json.loads(proc.stdout)["matches"][0]["line"], 12001)

    def test_equal_distance_tie_breaking_is_order_independent(self):
        path = self.root / "tie.dxf"
        path.write_text(
            "\n".join([
                "0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "6", "0", "ENDSEC",
                "0", "SECTION", "2", "ENTITIES",
                "0", "LWPOLYLINE", "5", "OUT", "8", "A", "90", "4", "70", "1",
                "10", "0", "20", "0", "10", "10", "20", "0",
                "10", "10", "20", "10", "10", "0", "20", "10",
                "0", "POINT", "5", "PT", "8", "B", "10", "0", "20", "0",
                "0", "LWPOLYLINE", "5", "IN", "8", "B", "90", "4", "70", "1",
                "10", "2", "20", "2", "10", "4", "20", "2",
                "10", "4", "20", "4", "10", "2", "20", "4",
                "0", "ENDSEC", "0", "EOF", "",
            ])
        )
        r1 = self.call("measure", ref=str(path), a=["OUT"], b=["PT", "IN"], relation="clearance")
        r2 = self.call("measure", ref=str(path), a=["OUT"], b=["IN", "PT"], relation="clearance")
        self.assertEqual(r1["status"], "VIOLATION")
        self.assertEqual(r2["status"], "VIOLATION")
        self.assertTrue(r1.get("contained"))
        self.assertTrue(r2.get("contained"))

    def test_recalc_rejects_watching_perturbed_literal_cell(self):
        from unittest.mock import patch

        path = self.root / "literal.xlsx"
        make_book(path)

        def fake_soffice(cmd, **kwargs):
            out_dir = pathlib.Path(cmd[cmd.index("--outdir") + 1])
            src = pathlib.Path(cmd[-1])
            shutil.copyfile(src, out_dir / (src.stem + ".xlsx"))
            return subprocess.CompletedProcess(cmd, 0)

        try:
            import openpyxl  # noqa: F401
        except ImportError:
            self.skipTest("openpyxl unavailable")

        with (
            patch.object(shutil, "which", return_value="/usr/bin/soffice"),
            patch.object(subprocess, "run", side_effect=fake_soffice),
        ):
            res = self.call(
                "recalc",
                ref=str(path),
                set=[{"cell": "Design!B1", "value": 99}],
                watch=["Design!B1"],
                expected_delta=95,
            )
        self.assertFalse(res["propagation_ok"])
        self.assertTrue(res["delta_ok"])
        self.assertEqual(res["status"], "FAIL")
        self.assertIn("Design!B1", res.get("non_formula_watch", []))
