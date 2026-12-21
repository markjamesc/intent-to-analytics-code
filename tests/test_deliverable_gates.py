"""Fictional fixtures. Run from the repository root."""
import io
import json
import re
import zipfile
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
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
