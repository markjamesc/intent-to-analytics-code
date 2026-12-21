import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook
from openpyxl.utils.cell import range_to_tuple

from .office import convert
from .embedded import reader_input, verify_embedded
from .common import compare, number, require

ERROR = re.compile(r"#(?:REF!|DIV/0!|VALUE!|NAME\?|N/A|NUM!|NULL!)", re.I)


def scan(book):
    for sheet in book:
        for cell in sheet._cells.values():
            require(cell.data_type != "e" and not ERROR.search(str(cell.value)),
                    f"{sheet.title}!{cell.coordinate} {cell.value}")


def cached(path, book, versions, allow_cached, limitations, source_file):
    values = load_workbook(source_file, data_only=True)
    scan(values)
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if office:
        with TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            versions["office"] = subprocess.check_output(
                [office, "--version"], text=True, timeout=15).strip()
            copy = folder / path.name
            source = folder / "input" / path.name
            source.parent.mkdir()
            # Re-serialize formulas without cached results, regardless of producer.
            book.save(source)
            versions["converter"] = convert(office, source, copy)
            values = load_workbook(copy, data_only=True)
            scan(values)
    else:
        require(allow_cached, "LibreOffice unavailable. Use --allow-cached to accept stale cache risk")
        limitations.append("Excel existing caches only (--allow-cached), may be stale")
    for sheet in book:
        for cell in sheet._cells.values():
            if cell.data_type == "f":
                require(values[sheet.title][cell.coordinate].value is not None,
                        f"missing formula cache {sheet.title}!{cell.coordinate}")
    return values, "LibreOffice recalculated" if office else "existing caches only"


def vector(book, formula):
    name, bounds = range_to_tuple(formula)
    sheet = book[name.replace("''", "'")]
    x, y, end_x, end_y = bounds
    require(1 <= x <= end_x <= sheet.max_column and 1 <= y <= end_y <= sheet.max_row
            and (x == end_x or y == end_y), f"invalid series range {formula}")
    data = [cell.value for row in sheet.iter_rows(min_row=y, max_row=end_y,
            min_col=x, max_col=end_x) for cell in row]
    require(all(v is not None and str(v).strip() for v in data), f"empty series data {formula}")
    return data


def verify(path, d, ref, c, versions, allow_cached, limitations):
    require(path.suffix.lower() == ".xlsx", "expected .xlsx")
    source_file = reader_input(path) if d.get("embedded_plots") else path
    book = load_workbook(source_file)
    require(set(d["sheets"]) <= set(book.sheetnames), "missing sheet")
    scan(book)
    if not d.get("require_formulas", True):
        limitations.append("Excel require_formulas=false")
    if d.get("embedded_plots") and not any(
            cell.data_type == "f" for sheet in book for cell in sheet._cells.values()):
        values, mode = book, "literal cells only"
    else:
        values, mode = cached(path, book, versions, allow_cached, limitations, source_file)
    yield "excel_cells", mode + ", no error tokens"

    def check(value, contract, key, location):
        require(set(key) == set(c["keys"]), f"invalid key {key}")
        index = tuple(key[k] for k in c["keys"])
        metric = contract["metric"]
        require(metric in c["value_columns"] and index in ref, f"unknown {metric} or {index}")
        if number(ref[index][metric]) is not None:
            require(type(value) in (int, float), f"{location} expected numeric cell")
        compare(value, ref[index][metric], c["tolerance"], location)

    if d.get("embedded_plots"):
        yield "excel_embedded_plots", verify_embedded(
            path, d["embedded_plots"], book, values, ref, c, check, versions, limitations)

    kpis, declared = d.get("kpis", []), d.get("charts", [])
    formulas = 0
    for kpi in kpis:
        sheet, addr = kpi["sheet"], kpi["cell"]
        formula = book[sheet][addr].data_type == "f"
        formulas += formula
        require(formula or not d.get("require_formulas", True), f"{sheet}!{addr} expected formula")
        check(values[sheet][addr].value, kpi, kpi["key"], f"{sheet}!{addr}")
    yield "excel_kpis", f"{len(kpis)} matched, {formulas} formulas"
    for chart in declared:
        charts = book[chart["sheet"]]._charts
        require(len(charts) >= chart["index"], f"missing chart on {chart['sheet']}")
        series = charts[chart["index"] - 1].series
        require(len(series) == len(chart["series"]), "series count mismatch")
        for item, contract in zip(series, chart["series"]):
            require(item.val and item.val.numRef, "expected range-backed chart series")
            formula = item.val.numRef.f
            points = vector(values, formula)
            require(all(type(v) in (int, float) for v in points), f"non-numeric series {formula}")
            require(len(points) == len(contract["keys"]), f"series length mismatch {formula}")
            categories = item.cat and (item.cat.strRef or item.cat.numRef)
            if categories:
                require("categories" not in contract, "unexpected category reference")
                labels = contract.get("category_labels")
                if labels is None:
                    fields = [k for k in c["keys"] if k != "grain"]
                    require(len(fields) == 1, "declare category_labels for composite keys")
                    labels = [key[fields[0]] for key in contract["keys"]]
                actual = [str(v) for v in vector(values, categories.f)]
                require(len(labels) == len(points) and actual == labels,
                        f"category mismatch {actual}, expected {labels}")
            else:
                require(contract.get("categories") == "none", "missing category reference")
            for value, key in zip(points, contract["keys"]):
                check(value, contract, key, f"{formula} {key}")
    yield "excel_charts", f"{len(declared)} declared charts matched"
