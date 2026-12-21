import os
import shutil
import subprocess
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from .common import compare, load, number, parity, read_json, require, rows


def shiny(base, artifact, member, d, ref, c, versions, limitations):
    limitations.append("Static Shiny inspection only, rendered values unverified")
    files = [(base / f).resolve() for f in d["files"]]
    require(all(f.is_relative_to(artifact) and f.is_file() for f in files), "missing app source")
    runner = os.getenv("DELIVERABLE_RSCRIPT") or shutil.which("Rscript")
    require(runner, "set DELIVERABLE_RSCRIPT")
    versions["Rscript"] = subprocess.check_output([runner, "--version"], stderr=subprocess.STDOUT,
                                                  timeout=15, text=True).strip()
    result = subprocess.run([runner, "--vanilla", Path(__file__).with_name("bindings.R"), *files],
                            capture_output=True, text=True, timeout=30)
    require(result.returncode == 0, "R parse failed " + result.stderr)
    yield "shiny_parse", "static check only"
    lines = result.stdout.splitlines()
    bindings = set(lines)
    for item in d["inputs"] + d["outputs"]:
        require(f"ui\t{item['id']}\t{item['ui']}" in bindings, f"missing UI {item['id']}")
    snapshot = member("snapshot")
    uncovered = set(c["value_columns"]) - {item["metric"] for item in d["outputs"]}
    if uncovered:
        limitations.append("No Shiny output for " + ", ".join(sorted(uncovered)))
    for item in d["outputs"]:
        require(item["metric"] in c["value_columns"], "unknown output metric")
        require(f"server\t{item['id']}\t{item['render']}" in bindings, f"missing server {item['id']}")
        output, metric = item["id"], item["metric"]
        require(sum(line.startswith(f"server\t{output}\t") for line in lines) == 1,
                f"ambiguous server bindings for {output}")
        require(f"literal\t{output}\t{snapshot.name}" in bindings,
                f"missing snapshot {snapshot.name} in output {output}")
        require(any(f"{kind}\t{output}\t{metric}" in bindings for kind in ("symbol", "literal")),
                f"missing metric {metric} in output {output}")
    member("manifest")
    yield "shiny_bindings", "UI, server and dependency manifest present"
    yield "shiny_snapshot_file", parity(load(snapshot, c), ref, c)


def predictions(path, test_ids, table, ref, c, limitations):
    models = {model: {} for (model,) in table}
    actuals = {}
    for row in rows(path, ["row_id", "model", "actual", "prediction"]):
        rid, model = row["row_id"], row["model"]
        require(model in models and rid in test_ids, f"unexpected prediction {model} {rid}")
        require(rid not in models[model], f"duplicate prediction {model} {rid}")
        actual, predicted = number(row["actual"]), number(row["prediction"])
        require(actual is not None and predicted is not None, "non-numeric prediction or actual")
        require(actuals.setdefault(rid, actual) == actual, f"inconsistent actual for {rid}")
        models[model][rid] = predicted

    checked = set()
    for model, values in models.items():
        require(values.keys() == test_ids, f"missing test predictions for {model}")
        errors = [values[rid] - actuals[rid] for rid in sorted(test_ids)]
        n = len(errors)
        mse = sum(e * e for e in errors) / n
        scores = {"mae": sum(map(abs, errors)) / n, "mse": mse, "rmse": mse.sqrt(),
                  "accuracy": Decimal(errors.count(0)) / n}
        if "r2" in {m.lower() for m in c["value_columns"]}:
            mean = sum(actuals.values()) / n
            total = sum((a - mean) ** 2 for a in actuals.values())
            if total:
                scores["r2"] = 1 - sum(e * e for e in errors) / total
        for metric in c["value_columns"]:
            if metric.lower() not in scores:
                continue
            checked.add(metric)
            for source, data in (("evaluation", table), ("Track B", ref)):
                compare(scores[metric.lower()], data[(model,)][metric], c["tolerance"],
                        f"recomputed {model} {metric} vs {source}")
    for metric in sorted(set(c["value_columns"]) - checked):
        limitations.append(f"ML metric {metric} not recomputed")
    return f"{len(test_ids)} test rows per model, recomputed {', '.join(sorted(checked)) or 'no metrics'}"


def ml(member, d, ref, c, limitations):
    if "rerun" not in d:
        limitations.append("No ML rerun declared")
    test_ids = set()
    group = d["split"] == "group"
    field = "entity" if group else "time"
    seen, entities = set(), {}
    parts = {"train": [], "validation": [], "test": []}
    for row in rows(member("splits"), ["row_id", "split", field], exact=False):
        rid, split, value = row["row_id"], row["split"], row[field]
        require(split in parts and rid not in seen, "invalid split or duplicate row ID")
        require(all(v.strip() == v and v and v != "NA" for v in (rid, value)), "invalid split field")
        seen.add(rid)
        if split == "test":
            test_ids.add(rid)
        if group:
            require(entities.setdefault(value, split) == split, "entity overlap")
        else:
            value = datetime.fromisoformat(value)
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
        parts[split].append(value)
    require(parts["train"] and parts["test"], "missing train/test split")
    if not group:
        ordered = [part for part in parts.values() if part]
        for left, right in zip(ordered, ordered[1:]):
            require(max(left) < min(right), "time-order violation")
    yield "ml_splits", f"{len(seen)} rows, {d['split']} boundaries respected"
    table = load(member("evaluation"), c)
    require((d["baseline"],) in table, "missing baseline")
    require(d["candidate"] != d["baseline"] and (d["candidate"],) in table, "missing candidate")
    require(all(number(row[m]) is not None for row in table.values() for m in c["value_columns"]),
            "non-numeric evaluation")
    yield "ml_evaluation", parity(table, ref, c)
    yield "ml_predictions", predictions(member("predictions"), test_ids, table, ref, c, limitations)
    seed = read_json(member("metadata"))["seed"]
    require(type(seed) is int and seed == d["seed"], "seed mismatch")
    yield "ml_seed", f"seed {seed} recorded"
    if "rerun" in d:
        yield "ml_rerun", parity(load(member("rerun"), c), ref, c)
