"""Run with python3 -m deliverable_gates.check --help."""
import argparse
import hashlib
import json
import platform
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from .common import ground, load, parity, read_json, require, validate


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def input_hashes(args, artifact):
    hashes = {}
    for name in ("spec", "track_a", "track_b"):
        hashes[name] = digest(getattr(args, name))
    require(artifact.exists(), "missing artifact")
    if artifact.is_file():
        hashes["artifact"] = {artifact.name: digest(artifact)}
    else:
        hashes["artifact"] = {}
        for path in sorted(artifact.rglob("*")):
            require(not path.is_symlink(), "unexpected symlink in bundle")
            if path.is_file():
                hashes["artifact"][str(path.relative_to(artifact))] = digest(path)
    require(hashes["artifact"], "empty artifact")
    if args.schema:
        hashes["provided_schema"] = digest(args.schema)
    return hashes


def source_hashes():
    root = Path(__file__).resolve().parent
    return {str(p.relative_to(root)): digest(p) for p in sorted(root.rglob("*"))
            if p.suffix in (".py", ".R", ".json") and p.is_file()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("spec", "schema", "track-a", "track-b", "artifact", "receipt"):
        parser.add_argument("--" + arg, type=Path, required=arg not in ("schema", "receipt"))
    parser.add_argument("--allow-cached", action="store_true",
                        help="accept existing Excel caches if LibreOffice is unavailable")
    args = parser.parse_args(argv)
    hashes, checks = {}, []
    versions = {"python": platform.python_version()}
    limitations = []
    report = dict(deliverable_type=None, limitations=limitations, verdict="FAIL",
                  timestamp=datetime.now(timezone.utc).isoformat(),
                  sha256=hashes, checks=checks, tool_versions=versions)
    stage = "inputs"
    schema = None

    def record(detail, status="PASS"):
        detail = " ".join(str(detail).split())
        print(status, stage, detail)
        checks.append(dict(name=stage, status=status, detail=detail))

    try:
        base = args.spec.resolve().parent
        artifact = args.artifact.resolve()
        hashes.update(input_hashes(args, artifact))
        report["source_sha256"] = source_hashes()
        stage = "metric_spec"
        versions["jsonschema"] = version("jsonschema")
        spec = read_json(args.spec)
        if isinstance(spec, dict) and isinstance(spec.get("deliverable_type"), str):
            report["deliverable_type"] = spec["deliverable_type"]
        validate(spec, "metric_spec")
        c, d = spec["canonical"], spec["deliverable"]
        record("schema valid, Owner Lock 1 recorded")
        stage = "grounding"
        schema = base / spec["sources"]["schema_snapshot"]
        hashes["schema"] = digest(schema)
        if args.schema:
            require(hashes["provided_schema"] == hashes["schema"], "snapshot differs from spec")
        else:
            limitations.append("No separate --schema supplied")
        snapshot = read_json(schema)
        validate(snapshot, "schema_snapshot")
        record(ground(spec, snapshot))
        report["tolerances"] = {k: float(v) for k, v in c["tolerance"].items()}
        if "tolerance_reason" in c:
            report["tolerance_reason"] = c["tolerance_reason"]
        stage = "track_parity"
        ref = load(args.track_b, c)
        record(parity(load(args.track_a, c), ref, c))

        def member(name):
            path = (base / d[name]).resolve()
            require(path.is_relative_to(artifact) and path.is_file() and path.stat().st_size,
                    f"missing or outside artifact {d[name]}")
            return path

        stage = spec["deliverable_type"]
        if stage == "excel":
            from .excel import verify
            versions["openpyxl"] = version("openpyxl")
            results = verify(artifact, d, ref, c, versions, args.allow_cached, limitations)
        else:
            require(artifact.is_dir(), "expected artifact directory")
            if stage == "shiny":
                from .bundles import shiny
                results = shiny(base, artifact, member, d, ref, c, versions, limitations)
            else:
                from .bundles import ml
                results = ml(member, d, ref, c, limitations)
        for name, detail in results:
            stage = name
            record(detail)
            stage = spec["deliverable_type"]
        stage = "input_integrity"
        current = input_hashes(args, args.artifact.resolve())
        current["schema"] = digest(schema)
        require(current == hashes and source_hashes() == report["source_sha256"],
                "input or gate source changed during verification")
        record("input and source hashes unchanged")
        report["verdict"] = "PASS"
    except Exception as exc:
        record(f"{type(exc).__name__}: {exc}", "FAIL")
    if args.receipt:
        try:
            dest = args.receipt.resolve()
            inputs = [args.spec, args.track_a, args.track_b, args.artifact, args.schema, schema]
            require(not any(p and p.exists() and dest.exists() and dest.samefile(p) for p in inputs),
                    "receipt would overwrite input")
            require(not dest.is_relative_to(args.artifact.resolve()), "keep receipt outside artifact")
            dest.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        except Exception as exc:
            print("FAIL receipt", type(exc).__name__, exc)
            return 1
    return int(report["verdict"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
