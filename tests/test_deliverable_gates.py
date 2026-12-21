"""Fictional fixtures. Run from the repository root."""
import io
import json
import re
import zipfile
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date, datetime
from xml.etree import ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference

from deliverable_gates.check import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples/deliverable"
OFFICE = shutil.which("soffice") or shutil.which("libreoffice")
DATA = "month,revenue\n2026-01,10\n2026-02,20\n"
EVAL = "model,mae\nmean,2\ntree,1\n"


class Gate(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copy(EXAMPLES / "schema_snapshot.json", self.root)
        self.fixture("shiny")

    def write(self, name, text):
        p = self.root / name
        p.parent.mkdir(exist_ok=True)
        p.write_text(text)
        return p

    def fixture(self, kind):
        self.spec = json.loads((EXAMPLES / f"metric_spec_{kind}.json").read_text())
        self.d = self.spec["deliverable"]
        self.metric = self.spec["metrics"][0]
        for name in ["a", "b"]:
            self.write(name, EVAL if kind == "ml" else DATA)
        if kind == "shiny":
            self.artifact = self.root / "app"
            self.app = """ui <- fluidPage(selectInput("month", "Month", 1:2),
                           textOutput("revenue"))
server <- function(input, output) {
  output$revenue <- renderText({read.csv("metrics.csv")$revenue[as.integer(input$month)]})
}
shinyApp(ui, server)
"""
            self.write("app/app.R", self.app)
            self.write("app/metrics.csv", DATA)
            self.write("app/packages.txt", "shiny")
        if kind == "ml":
            self.artifact = self.root / "pipeline"
            self.pred = "row_id,model,actual,prediction\n3,mean,4,2\n3,tree,4,5\n"
            self.write(self.d["predictions"], self.pred)
            self.write(self.d["evaluation"], EVAL)
            self.write(self.d["rerun"], EVAL)
            self.write(self.d["metadata"], '{"seed":17}')
            self.splits = "row_id,split,entity,time\n1,train,a,2026-01-01\n2,validation,b,2026-02-01\n3,test,c,2026-03-01\n"
            self.write(self.d["splits"], self.splits)
        if kind == "excel":
            self.artifact = self.root / "book.xlsx"
            self.book = Workbook()
            self.summary = self.book.active
            self.summary.title = "Summary"
            self.summary["B2"] = "=Monthly!B2"
            self.month = self.book.create_sheet("Monthly")
            self.month.append(["Month", "Revenue"])
            self.month.append(["Jan", 10])
            self.month.append(["Feb", 20])
            chart = BarChart()
            chart.add_data(Reference(self.month, min_col=2, min_row=2, max_row=3))
            chart.set_categories(Reference(self.month, min_col=1, min_row=2, max_row=3))
            self.month.add_chart(chart, "D2")

    def gate(self, failure=None, *, cached=False, save=True):
        if save and self.spec["deliverable_type"] == "excel":
            self.book.save(self.artifact)
        spec = self.write("spec.json", json.dumps(self.spec))
        receipt = self.root / "receipt.json"
        out = io.StringIO()
        with redirect_stdout(out):
            rc = main(list(map(str, ["--spec", spec, "--track-a", self.root / "a",
                                    "--track-b", self.root / "b", "--artifact", self.artifact,
                                    "--receipt", receipt])) + (["--allow-cached"] if cached else []))
        report = json.loads(receipt.read_text())
        self.report = report
        self.assertEqual(rc, int(bool(failure)), out.getvalue())
        self.assertEqual(report["verdict"], "FAIL" if failure else "PASS")
        if failure:
            self.assertIn(failure, report["checks"][-1]["detail"], out.getvalue())
        else:
            self.assertEqual(set(report["sha256"]), {"spec", "schema", "track_a", "track_b", "artifact"})
        return out.getvalue()

    def test_grounding(self):
        self.metric["columns"].append("orders.typo")
        self.gate("orders.typo")
        self.metric["columns"].pop()
        self.metric["filters"] = ["orders.bad = 1"]
        self.gate("orders.bad")

    def test_required(self):
        for field in ["tables", "columns", "joins", "filters", "deduplication", "date_window"]:
            with self.subTest(field=field):
                value = self.metric.pop(field)
                self.gate(field)
                self.metric[field] = value
        self.spec["lock"]["owner_lock_1"] = False
        self.gate("owner_lock_1")

    def test_contract(self):
        self.metric["date_window"]["start"] = "2026-02-30"
        self.gate("date_window")
        self.metric["date_window"] = {"none": True, "reason": "All orders"}
        self.spec["metrics"].append(dict(self.metric, label="Duplicate"))
        self.gate("duplicate")
        self.spec["metrics"].pop()
        self.spec["canonical"]["value_columns"] = ["other"]
        self.gate("unmatched")

    def test_malformed(self):
        self.write("schema_snapshot.json", "{")
        self.gate("Expecting")
        self.spec["canonical"]["tolerance"]["abs"] = float("nan")
        self.gate("invalid JSON number")

    def test_bad_tracks(self):
        for data, reason in [(DATA.replace(",10", ",11"), "expected 10"),
                             (DATA.replace("01,", "03,"), "key mismatch"),
                             (DATA + "2026-01,10\n", "duplicate key"),
                             (DATA.replace("month", "day"), "invalid columns"),
                             (DATA.replace(",10", ",NA"), "expected 10"),
                             (DATA.replace(",10", ",NaN"), "invalid number"),
                             (DATA.replace(",10", ",Inf"), "invalid number")]:
            with self.subTest(data=data):
                self.write("a", data)
                self.gate(reason)

    def test_shiny_and_tolerance(self):
        self.write("a", "month,revenue\n2026-02,20.000000001\n2026-01,10\n")
        self.assertIn("static check only", self.gate())

    def test_text_na(self):
        for path in ("a", "b", self.d["snapshot"]):
            self.write(path, DATA.replace(",10", ",NA").replace(",20", ",ok"))
        self.gate()

    def test_shiny_parse(self):
        self.write("app/app.R", self.app + "(")
        self.gate("parse failed")

    def test_bindings(self):
        self.write("app/app.R", self.app.replace("output$", "# output$"))
        self.gate("missing server")
        self.write("app/app.R", self.app.replace("selectInput", "other"))
        self.gate("missing UI")

    def test_bundle(self):
        self.write(self.d["snapshot"], DATA.replace(",10", ",12"))
        self.gate("expected 10")
        (self.root / self.d["manifest"]).unlink()
        self.gate("packages.txt")

    def embedded_fixture(self):
        self.fixture("excel")
        self.book = Workbook()
        self.book.remove(self.book.active)
        self.spec["canonical"]["keys"] = ["grain", "month"]
        for path in ("a", "b"):
            self.write(path, "grain,month,revenue\nEast,Jan,0.1\nEast,Feb,0.2\nWest,Mar,0.3\n")
        entries = []
        self.d = self.spec["deliverable"] = {"sheets": ["East", "West"], "embedded_plots": entries}
        for name in self.d["sheets"]:
            sheet = self.book.create_sheet(name)
            sheet.freeze_panes = "B2"
            sheet.append(["Month", "Share"])
            for month, share in ([("Jan", .1), ("Feb", .2)] if name == "East" else [("Mar", .3)]):
                sheet.append([month, share])
                sheet.cell(sheet.max_row, 2).number_format = "0.0%"
            entries.append(dict(sheet=name, min_plots=1, freeze_panes="B2", table=dict(
                header_row=1, key_columns={"month": "Month"}, metric_columns={"revenue": "Share"},
                percent_columns=["Share"])))
        self.east = self.book["East"]

    def add_plots(self, *names, image_format="PNG"):
        from openpyxl.drawing.image import Image
        try:
            from PIL import Image as Raster
        except ImportError:
            self.skipTest("openpyxl image fixtures require Pillow")
        for name in names:
            data = io.BytesIO()
            Raster.new("RGB", (8, 6), "green").save(data, format=image_format)
            self.book[name].add_image(Image(data), "D2")

    def test_embedded_openxlsx(self):
        import os
        import subprocess
        r = os.environ.get("DELIVERABLE_RSCRIPT") or shutil.which("Rscript")
        probe = 'quit(status=as.integer(!requireNamespace("openxlsx", quietly=TRUE) || !capabilities("png")))'
        if not r or subprocess.call([r, "-e", probe]):
            self.skipTest("requires R with openxlsx")
        self.embedded_fixture()
        subprocess.run([r, "-e", """
library(openxlsx)
wb <- createWorkbook()
pdf(NULL)
dev.control(displaylist = "enable")
for (name in c("East", "West")) {
  addWorksheet(wb, name)
  freezePane(wb, name, firstActiveRow = 2, firstActiveCol = 2)
  tbl <- data.frame(Month = c("Jan", "Feb", "Mar"), Share = (1:3) / 10)
  tbl <- tbl[if (name == "East") 1:2 else 3, ]
  writeData(wb, name, tbl)
  addStyle(wb, name, createStyle(numFmt = "PERCENTAGE"), rows = 1 + seq_len(nrow(tbl)), cols = 2)
  barplot(tbl$Share)
  insertPlot(wb, name, startCol = 5, fileType = "png")
}
dev.off()
saveWorkbook(wb, "book.xlsx")
"""], cwd=self.root, check=True, stdout=subprocess.PIPE)
        self.assertIn("excel_embedded_plots East=1, West=1", self.gate(save=False))

    def test_embedded_scope(self):
        self.embedded_fixture()
        self.east.title = "Other"
        self.d["sheets"][0] = "Other"
        self.d["charts"] = []
        self.d["embedded_plots"][0].update(sheet="Other", scope={"grain": "East"})
        self.add_plots("Other", "West")
        self.gate()
        self.d["embedded_plots"][0]["min_plots"] = 2
        self.gate("only 1 anchored", save=False)
        self.d["embedded_plots"][0]["min_plots"] = 0
        self.gate("min_plots", save=False)
        self.d["embedded_plots"] = []
        self.gate("not valid", save=False)

    def test_embedded_missing_or_wrong_sheet(self):
        for plots in [(), ("West", "West")]:
            with self.subTest(plots=plots):
                self.embedded_fixture()
                self.add_plots(*plots)
                self.gate("East only 0 anchored")

    def test_embedded_mixed_chart_and_picture(self):
        self.fixture("excel")
        self.summary["B2"] = 10
        self.d["require_formulas"] = False
        self.month["A2"], self.month["A3"] = "2026-01", "2026-02"
        self.d["charts"][0]["series"][0].pop("category_labels")
        self.d["embedded_plots"] = [dict(sheet="Monthly", min_plots=1, table=dict(
            header_row=1, key_columns={"month": "Month"}, metric_columns={"revenue": "Revenue"}))]
        self.gate("Monthly only 0 anchored")
        self.add_plots("Monthly", image_format="JPEG")
        self.assertIn("excel_charts 1 declared", self.gate())
        self.d["charts"][0]["index"] = 2
        self.gate("missing chart", save=False)

    def edit_part(self, name, edit):
        with zipfile.ZipFile(io.BytesIO(self.artifact.read_bytes())) as src, \
                zipfile.ZipFile(self.artifact, "w") as dst:
            self.assertIn(name, src.namelist())
            for part in src.namelist():
                data = src.read(part)
                if part == name:
                    root = ET.fromstring(data)
                    edit(root)
                    data = ET.tostring(root)
                dst.writestr(part, data)

    def plotted_book(self):
        self.embedded_fixture()
        self.add_plots("East", "West")
        self.book.save(self.artifact)

    def test_embedded_frozen_boundary(self):
        for state, split, top, valid in [
            ("frozen", 1, "B40", True), ("frozenSplit", 1, "B40", True),
            ("frozen", 5, "B2", False), ("frozen", None, "B2", False),
            ("split", 1, "B2", False),
        ]:
            with self.subTest(state=state, split=split):
                self.embedded_fixture()
                pane = self.east.sheet_view.pane
                pane.state, pane.ySplit, pane.topLeftCell = state, split, top
                self.add_plots("East", "West")
                self.gate(None if valid else "frozen pane")

    def test_embedded_duplicate_anchor(self):
        self.plotted_book()
        self.d["embedded_plots"][0]["min_plots"] = 2
        self.edit_part("xl/drawings/drawing1.xml", lambda root: root.append(root[0]))
        self.gate("East only 1 anchored", save=False)

    def test_embedded_hidden_picture(self):
        for flag in ("1", "true"):
            with self.subTest(flag=flag):
                self.plotted_book()
                self.edit_part("xl/drawings/drawing1.xml",
                               lambda root: root.find(".//{*}cNvPr").set("hidden", flag))
                self.gate("East only 0 anchored", save=False)

    def test_embedded_missing_or_zero_extent(self):
        for kind in ("zero", "missing", "absolute", "twoCell"):
            with self.subTest(kind=kind):
                self.plotted_book()

                def collapse(root):
                    anchor = root[0]
                    ext = anchor.find("{*}ext")
                    if kind == "zero":
                        ext.set("cx", "0")
                    elif kind == "missing":
                        anchor.remove(ext)
                    elif kind == "absolute":
                        anchor.tag = anchor.tag.replace("oneCell", "absolute")
                        start = anchor.find("{*}from")
                        start.clear()
                        start.tag = start.tag.replace("}from", "}pos")
                        start.attrib.update(x="0", y="0")
                        ext.set("cy", "0")
                    else:
                        anchor.tag = anchor.tag.replace("oneCell", "twoCell")
                        anchor.remove(ext)
                        end = deepcopy(anchor.find("{*}from"))
                        end.tag = end.tag.replace("from", "to")
                        anchor.insert(1, end)

                self.edit_part("xl/drawings/drawing1.xml", collapse)
                self.gate("East only 0 anchored", save=False)

    def test_embedded_hidden_sheet(self):
        for state in ("hidden", "veryHidden"):
            with self.subTest(state=state):
                self.embedded_fixture()
                self.east.sheet_state = state
                self.add_plots("East", "West")
                self.gate("hidden sheet East")

    def test_embedded_shared_drawing(self):
        self.plotted_book()
        self.d["embedded_plots"].pop()
        self.edit_part("xl/worksheets/_rels/sheet1.xml.rels",
                       lambda root: root[0].set("Target", "../drawings/drawing2.xml"))
        self.gate("shared drawing", save=False)

    def test_embedded_percent_literals(self):
        for fmt in ('0"%"', r"0\%", '0" percent %"'):
            with self.subTest(fmt=fmt):
                self.embedded_fixture()
                self.east["B2"].number_format = fmt
                self.add_plots("East", "West")
                self.gate("percentage format")

    def test_embedded_pillow_receipt(self):
        self.plotted_book()
        import PIL
        self.gate(save=False)
        self.assertEqual(self.report["tool_versions"]["Pillow"], PIL.__version__)
        with patch.dict("sys.modules", {"PIL": None}):
            self.gate(save=False)
        self.assertNotIn("Pillow", self.report["tool_versions"])
        self.assertIn("structural only", str(self.report["limitations"]))

    def test_embedded_group_picture(self):
        self.plotted_book()

        def group(root):
            anchor = root[0]
            pic = anchor.find("{*}pic")
            anchor.remove(pic)
            prefix = pic.tag.removesuffix("pic")
            container = ET.Element(prefix + "grpSp")
            props = ET.SubElement(container, prefix + "nvGrpSpPr")
            ET.SubElement(props, prefix + "cNvPr", id="2", name="Group")
            ET.SubElement(props, prefix + "cNvGrpSpPr")
            ET.SubElement(container, prefix + "grpSpPr")
            container.append(pic)
            anchor.insert(2, container)

        self.edit_part("xl/drawings/drawing1.xml", group)
        self.gate(save=False)

    def test_embedded_encoded_target(self):
        self.plotted_book()
        self.edit_part("xl/drawings/_rels/drawing1.xml.rels",
                       lambda root: root[0].set("Target", "../media/image%31.png"))
        self.gate(save=False)

    def test_embedded_date_keys(self):
        self.embedded_fixture()
        self.east["A2"] = date(2026, 1, 1)
        self.east["A3"] = datetime(2026, 2, 1, 12)
        for name in ("a", "b"):
            data = (self.root / name).read_text()
            self.write(name, data.replace("Jan", "2026-01-01").replace("Feb", "2026-02-01"))
        self.add_plots("East", "West")
        self.gate()

    def test_embedded_anchor_types(self):
        from openpyxl.drawing.spreadsheet_drawing import AbsoluteAnchor, TwoCellAnchor
        self.embedded_fixture()
        self.add_plots("East", "West")
        anchor = AbsoluteAnchor()
        anchor.ext.cx, anchor.ext.cy = 80000, 60000
        self.east._images[0].anchor = anchor
        two_cell = TwoCellAnchor()
        two_cell.to.col, two_cell.to.rowOff = 2, 60000
        self.book["West"]._images[0].anchor = two_cell
        self.gate()

    def test_embedded_bad_media(self):
        self.embedded_fixture()
        self.add_plots("East", "West")
        self.book.save(self.artifact)
        original = self.artifact.read_bytes()
        for bad in (b"", b"not png", b"\x89PNG\r\n\x1a\n"):
            with self.subTest(data=bad):
                with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(self.artifact, "w") as dst:
                    for name in src.namelist():
                        dst.writestr(name, bad if name.endswith("image1.png") else src.read(name))
                self.gate("invalid image", save=False)

    def test_embedded_table(self):
        for change, reason in [
            (lambda s: setattr(s, "freeze_panes", None), "frozen pane"),
            (lambda s: setattr(s, "freeze_panes", "C2"), "frozen pane"),
            (lambda s: setattr(s["B2"], "value", .4), "expected 0.1"),
            (lambda s: s.delete_rows(3), "missing keys"),
            (lambda s: s.append(["Apr", .1]), "extra key"),
            (lambda s: s.append(["Jan", .1]), "duplicate key"),
            (lambda s: setattr(s["B2"], "value", "0.1"), "numeric cell"),
            (lambda s: setattr(s["B2"], "value", None), "numeric cell"),
            (lambda s: setattr(s["B2"], "number_format", "General"), "percentage format"),
            (lambda s: setattr(s["B1"], "value", "Other"), "missing header"),
            (lambda s: setattr(s["C1"], "value", "Share"), "duplicate header"),
            (lambda s: setattr(s["F2"], "value", "#REF!"), "#REF!"),
        ]:
            with self.subTest(reason=reason):
                self.embedded_fixture()
                change(self.east)
                self.gate(reason)

    def test_excel_cache_required(self):
        self.fixture("excel")
        with patch("shutil.which", return_value=None):
            self.gate("--allow-cached")
            self.gate("missing formula cache", cached=True)

    def test_excel_ranges_and_sheets(self):
        self.fixture("excel")
        self.summary["B2"] = 10
        self.d["require_formulas"] = False
        with patch("shutil.which", return_value=None):
            self.gate(cached=True)
            self.assertIn("existing caches", str(self.report["limitations"]))
            self.assertIn("require_formulas=false", str(self.report["limitations"]))
            self.month._charts[0].series[0].val.numRef.f = "'Monthly'!$B$2:$B$5"
            self.gate("invalid series range", cached=True)
            self.d["sheets"].append("Absent")
            self.gate("missing sheet")

    @unittest.skipUnless(OFFICE, "requires LibreOffice")
    def test_excel(self):
        self.fixture("excel")
        self.gate()
        self.summary["C1"] = "=1/0"
        self.gate("#DIV/0!")
        self.summary["C1"] = None
        self.summary["B2"] = "=2+9"
        self.gate("expected 10")
        self.summary["B2"] = 10
        self.gate("expected formula")
        self.summary["B2"] = "=10"
        self.month["B3"] = 30
        self.gate("expected 20")
        self.month._charts.clear()
        self.gate("missing chart")

    def test_ml_splits(self):
        self.fixture("ml")
        self.gate()
        for before, after, reason in [("test,c", "test,a", "entity overlap"),
                                      ("3,test", "1,test", "duplicate row")]:
            self.write(self.d["splits"], self.splits.replace(before, after))
            self.gate(reason)
        self.d["split"] = "time"
        self.write(self.d["splits"], self.splits)
        self.gate()
        self.write(self.d["splits"], self.splits.replace("03-01", "02-01"))
        self.gate("time-order")

    def test_ml_results(self):
        self.fixture("ml")
        for path, data, why in [("evaluation", "model,mae\ntree,1\n", "missing baseline"),
                                ("evaluation", "model,mae\nmean,2\n", "missing candidate"),
                                ("evaluation", EVAL.replace(",2", ",3"), "expected 2"),
                                ("rerun", EVAL.replace(",1", ",0"), "expected 1"),
                                ("metadata", '{"seed":18}', "seed mismatch")]:
            p = self.root / self.d[path]
            original = p.read_text()
            p.write_text(data)
            self.gate(why)
            p.write_text(original)


    def test_bare_identifiers(self):
        self.metric["filters"] = ["statuz = 'paid' AND amout > 0"]
        self.gate("statuz")
        self.metric["filters"] = ["status = 'it''s e.g. orders.fake' AND amount > 1e-3"]
        self.metric["definition"] = "Revenue, e.g. this.month"
        self.metric["aggregation"] = "SUM(amout)"
        self.gate("amout")
        self.metric["aggregation"] = "SUM(CASE WHEN amount IS NULL THEN 0 ELSE amount END)"
        self.gate()

    def test_strftime(self):
        call = "strftime('%m', date(orders.day))"
        for op in ["=", "<>", "!=", "<", "<=", ">", ">="]:
            for expr in [f"{call} {op} 3", f"-3.0 {op} ({call})"]:
                with self.subTest(expr=expr):
                    self.metric["filters"] = [expr]
                    self.gate("rc24.1")
        self.metric["filters"] = [f"CAST({call} AS INTEGER) = 3", f"{call} = '03'"]
        self.metric["aggregation"] = f"SUM(CASE WHEN {call}=3 THEN amount END)"
        self.gate("rc24.1")
        self.metric["aggregation"] = "SUM(amount)"
        self.gate()

    def test_tolerance_bounds(self):
        c = self.spec["canonical"]
        c["tolerance"] = {"rel": 1, "abs": 0}
        self.gate("rel")
        c["tolerance"] = {"rel": .01, "abs": .005}
        self.gate("tolerance_reason")
        c["tolerance_reason"] = " "
        self.gate("tolerance_reason")
        c["tolerance_reason"] = "Rounded to cents"
        self.gate()

    def test_shiny_snapshot_binding(self):
        expr = 'read.csv("metrics.csv")$revenue[as.integer(input$month)]'
        for replacement, why in [('42', 'missing snapshot'), ('read.csv("metrics.csv")[,2]', 'missing metric')]:
            self.write("app/app.R", self.app.replace(expr, replacement) + '\nunused <- "metrics.csv"')
            self.gate(why)
        helpers = 'path <- "metrics.csv"\nfetch <- function() read.csv(path)\n'
        self.write("app/app.R", helpers + self.app.replace(expr, 'fetch()$revenue'))
        self.gate()
        self.assertIn("Static Shiny", str(self.report["limitations"]))

    def test_shiny_coverage(self):
        self.spec["metrics"].append(dict(self.metric, id="total"))
        self.spec["canonical"]["value_columns"].append("total")
        for path in ("a", "b", self.d["snapshot"]):
            self.write(path, "month,revenue,total\n2026-01,10,10\n")
        self.gate()
        self.assertIn("No Shiny output for total", self.report["limitations"])
        self.write("app/app.R", self.app.replace(
            "\n}\n", "\n  output$revenue <- renderText({42})\n}\n"))
        self.gate("ambiguous server")

    def test_ui_scope(self):
        self.write("app/app.R", self.app.replace('textOutput("revenue")', 'NULL')
                   + '\ntextOutput("revenue")')
        self.gate("missing UI")

    def test_receipt_and_mutation(self):
        self.gate()
        self.assertEqual(self.report["deliverable_type"], "shiny")
        self.assertEqual(len(self.report["source_sha256"]["bindings.R"]), 64)
        from deliverable_gates.common import parity

        def change(*args):
            self.write("a", DATA + "\n")
            return parity(*args)

        with patch("deliverable_gates.check.parity", change):
            self.gate("changed during verification")

    @unittest.skipUnless(OFFICE, "requires LibreOffice")
    def test_stale_cache(self):
        self.fixture("excel")
        self.summary["B2"] = "=2+9"
        self.book.save(self.artifact)
        with zipfile.ZipFile(self.artifact) as z:
            files = {name: z.read(name) for name in z.namelist()}
        xml = "xl/worksheets/sheet1.xml"
        files[xml] = re.sub(rb"<f>2\+9</f>(?:<v></v>|<v/>)?", b"<f>2+9</f><v>10</v>", files[xml])
        self.assertIn(b"<v>10</v>", files[xml])
        for tag in (b"", b"<Application>Microsoft Excel</Application>"):
            app = "docProps/app.xml"
            files[app] = re.sub(rb"<Application>.*?</Application>", b"", files[app])
            files[app] = files[app].replace(b"</Properties>", tag + b"</Properties>")
            with zipfile.ZipFile(self.artifact, "w") as z:
                for name, data in files.items():
                    z.writestr(name, data)
            self.gate("got 11, expected 10", save=False)
            with patch("shutil.which", return_value=None):
                self.gate("--allow-cached", save=False)
                self.gate(cached=True, save=False)

    @patch("shutil.which", return_value=None)
    def test_excel_categories(self, _):
        self.fixture("excel")
        self.d["require_formulas"] = False
        self.summary["B2"] = 10
        series = self.d["charts"][0]["series"][0]
        self.month["A2"], self.month["A3"] = "Feb", "Jan"
        self.gate("category mismatch", cached=True)
        series["category_labels"] = ["Feb"]
        self.gate("category mismatch", cached=True)
        del series["category_labels"]
        self.gate("category mismatch", cached=True)
        self.month["A2"], self.month["A3"] = "2026-01", "2026-02"
        self.gate(cached=True)
        self.month._charts[0].series[0].cat = None
        self.gate("missing category", cached=True)
        series["categories"] = "none"
        self.gate(cached=True)

    @patch("shutil.which", return_value=None)
    def test_excel_text_numbers(self, _):
        self.fixture("excel")
        self.d["require_formulas"] = False
        self.summary["B2"] = "10"
        self.gate("numeric cell", cached=True)
        self.summary["B2"] = 10
        self.month["B2"] = "10"
        self.gate("non-numeric series", cached=True)

    def test_ml_predictions(self):
        self.fixture("ml")
        for data, why in [
            (self.pred.replace("3,mean", "1,mean"), "unexpected prediction"),
            (self.pred.replace("3,tree", "2,tree"), "unexpected prediction"),
            (self.pred.replace("3,tree,4,5\n", ""), "missing test"),
            (self.pred + "3,mean,4,2\n", "duplicate prediction"),
            (self.pred.replace("4,5", "NaN,5"), "invalid number"),
            (self.pred.replace("4,5", "4,Inf"), "invalid number"),
            (self.pred.replace("4,5", "4,bad"), "non-numeric"),
            (self.pred.replace("4,5", "5,6"), "inconsistent actual"),
            (self.pred.replace("4,5", "4,6"), "recomputed tree mae"),
        ]:
            with self.subTest(data=data):
                self.write(self.d["predictions"], data)
                self.gate(why)
        del self.d["predictions"]
        self.gate("predictions")

    def test_ml_recomputation(self):
        self.fixture("ml")
        del self.d["rerun"]
        self.write(self.d["splits"], self.splits + "4,test,d,2026-04-01\n")
        self.write(self.d["predictions"], self.pred + "4,tree,2,2\n4,mean,2,2\n")
        for metric in ("rmse", "accuracy", "r2", "custom"):
            self.spec["metrics"].append(dict(self.metric, id=metric))
            self.spec["canonical"]["value_columns"].append(metric)
            self.d["evaluation_metrics"].append(metric)
        data = "model,mae,rmse,accuracy,r2,custom\nmean,1,1.41421356237,0.5,-1,1\ntree,0.5,0.70710678119,0.5,0.5,2\n"
        for wrong, why in [(data, None), (data.replace("1.41421356237", "1"), "mean rmse"),
                           (data.replace(",0.5,2", ",1,2"), "tree r2"),
                           (data.replace(",0.5,-1", ",1,-1"), "mean accuracy")]:
            for path in ("a", "b", self.d["evaluation"]):
                self.write(path, wrong)
            self.gate(why)
            if not why:
                self.assertIn("custom not recomputed", str(self.report["limitations"]))
                self.assertIn("No ML rerun", str(self.report["limitations"]))


if __name__ == "__main__":
    unittest.main()
