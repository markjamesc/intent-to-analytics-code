import csv
import json
import re
from datetime import datetime
from math import isfinite
from decimal import Decimal, InvalidOperation
from pathlib import Path


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def unique_object(items):
    result = dict(items)
    require(len(result) == len(items), "duplicate JSON property")
    return result


def reject_constant(token):
    raise ValueError(f"invalid JSON number {token}")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                      parse_float=Decimal, parse_constant=reject_constant)


def validate(value, name):
    import jsonschema
    schema = read_json(Path(__file__).parent / "schemas" / (name + ".schema.json"))
    validator = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    error = next(validator.iter_errors(value), None)
    if error:
        raise ValueError(f"{error.json_path} {error.message}")


SQL_WORDS = set("""
and or not in is null between like case when then else end cast as integer real text
sum count avg min max distinct coalesce strftime date substr true false abs round
lower upper trim length ifnull nullif datetime julianday numeric float total
""".split())
NUMERIC = r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
OPERATOR = r"(?:==?|<>|!=|<=?|>=?)"


def expression_refs(expr, tables, declared):
    # Only a lexical check of the supported SQL fragments, never execute them.
    sql = re.sub(r"'(?:''|[^'])*'" + '|' + r'"(?:""|[^"])*"', "?", expr)
    sql = re.sub(r"\b([A-Za-z_]\w*)\s*\.\s*([A-Za-z_]\w*)", r"\1.\2", sql)
    qualified = set(re.findall(r"\b[A-Za-z_]\w*\.[A-Za-z_]\w*\b", sql))
    allowed = set(declared) | {col for t in declared for col in tables[t]}
    bare = re.sub(r"\b[A-Za-z_]\w*\.[A-Za-z_]\w*\b", " ", sql)
    bare = re.sub(rf"(?<!\w){NUMERIC}\b", " ", bare)
    for word in re.findall(r"\b[A-Za-z_]\w*", bare):
        require(word.lower() in SQL_WORDS or word in allowed, f"ungrounded identifier {word}")

    # Find the matching close even for nested date functions. Strip redundant
    # grouping around the operands, leaving CAST(... AS INTEGER) intact.
    sql = re.sub(r"\s+", " ", sql.lower())
    for call in re.finditer(r"\bstrftime\s*\(", sql):
        depth = 1
        for end in range(call.end(), len(sql)):
            depth += (sql[end] == "(") - (sql[end] == ")")
            if not depth:
                break
        require(depth == 0, "unclosed strftime")
        left, right = sql[:call.start()].rstrip(), sql[end + 1:].lstrip()
        while left.endswith("(") and right.startswith(")"):
            left, right = left[:-1].rstrip(), right[1:].lstrip()
        numeric = rf"[+-]?\s*{NUMERIC}"
        require(not re.match(rf"{OPERATOR}\s*(?:\(\s*)*{numeric}", right)
                and not re.search(rf"(?<!\w){numeric}(?:\s*\))*\s*{OPERATOR}$", left),
                "rc24.1 requires CAST(strftime(...) AS INTEGER) for numeric comparison")
    return qualified


def ground(spec, snapshot):
    require(datetime.fromisoformat(spec["lock"]["locked_at"]).tzinfo is not None,
            "locked_at requires a timezone")
    tables = snapshot["tables"]
    canonical = spec["canonical"]
    ids = [m["id"] for m in spec["metrics"]]
    require(len(ids) == len(set(ids)) and set(ids) == set(canonical["value_columns"]),
            "duplicate or unmatched metric IDs")
    require(set(ids).isdisjoint(canonical["keys"]), "metric overlaps key")
    for t in canonical["tolerance"].values():
        require(isfinite(float(t)) and t >= 0 and (not t or float(t) > 0), "invalid tolerance")
    tolerance = canonical["tolerance"]
    require(tolerance["rel"] <= Decimal("0.01"), "relative tolerance exceeds 0.01")
    require(tolerance["abs"] <= Decimal("1e-6") or canonical.get("tolerance_reason", "").strip(),
            "absolute tolerance above 1e-6 requires tolerance_reason")
    for m in spec["metrics"]:
        require(set(m["tables"]) <= tables.keys(), f"unknown table for {m['id']}")
        known = {f"{t}.{c}" for t in m["tables"] for c in tables[t]}
        refs = set(m["columns"]) | set(m["deduplication"]["keys"])
        window = m["date_window"]
        if "column" in window:
            refs.add(window["column"])
            require(window["start"] <= window["end"], "reversed date window")
        joined = {m["tables"][0]}
        for join in m["joins"]:
            refs.update([join["left"], join["right"]])
        for _ in m["tables"]:
            for join in m["joins"]:
                pair = {join[side].split(".")[0] for side in ("left", "right")}
                if joined & pair:
                    joined.update(pair)
        require(set(m["tables"]) <= joined, f"{m['id']} missing join keys")
        for expr in [m["aggregation"], *m["filters"]]:
            refs.update(expression_refs(expr, tables, m["tables"]))
        require(refs <= known, f"{m['id']} unknown references {sorted(refs-known)}")
        require(refs <= set(m["columns"]), f"{m['id']} incomplete column list")
    if spec["deliverable_type"] == "ml":
        d = spec["deliverable"]
        require(d["target"] in {f"{t}.{c}" for t in tables for c in tables[t]}, "unknown target")
        require(canonical["keys"] == ["model"] and set(d["evaluation_metrics"]) == set(ids),
                "expected model key and declared evaluation metrics")
    return f"{len(ids)} grounded metrics"


def rows(path, columns, exact=True):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        header = next(reader, [])
        require(len(header) == len(set(header)) and all(h.strip() for h in header)
                and set(columns) <= set(header) and (not exact or len(columns) == len(header)),
                f"{path.name} invalid columns {header}")
        for line in reader:
            require(len(line) == len(header), f"{path.name} malformed row {reader.line_num}")
            yield dict(zip(header, line))


def number(value):
    require(value is not None and str(value).strip(), "blank value")
    text = str(value)
    try:
        n = Decimal(text)
    except InvalidOperation:
        return None
    require(n.is_finite() and "_" not in text, f"invalid number {text}")
    return n


def load(path, c):
    data = {}
    for row in rows(path, c["keys"] + c["value_columns"]):
        key = tuple(row[k] for k in c["keys"])
        require(all(v.strip() and v != "NA" for v in key), "blank or NA key")
        require(key not in data, f"duplicate key {key}")
        for metric in c["value_columns"]:
            number(row[metric])
        data[key] = row
    require(data, f"{path.name} empty dataset")
    return data


def compare(actual, expected, tolerance, where):
    a, b = number(actual), number(expected)
    if a is None or b is None:
        ok = actual == expected
    else:
        limit = max(Decimal(tolerance["abs"]), Decimal(tolerance["rel"]) * max(abs(a), abs(b)))
        ok = abs(a - b) <= limit
    require(ok, f"{where} got {actual}, expected {expected}")


def parity(data, ref, c):
    require(data.keys() == ref.keys(), f"key mismatch {next(iter(data.keys() ^ ref.keys()), '')}")
    for key in ref:
        for metric in c["value_columns"]:
            compare(data[key][metric], ref[key][metric], c["tolerance"], (key, metric))
    return f"{len(ref)} keys, 0 differences beyond tolerance"
