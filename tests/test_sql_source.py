"""Test with a disposable MySQL 8 data directory; no socket or existing DB access.

Set MYSQL_TEST_SERVER to mysqld and optionally MYSQL_TEST_BASEDIR to its install
prefix. MySQL's --initialize-insecure --init-file executes fixtures and the real
SQL in the disposable directory, writes local evidence, then exits. No server is
left listening. The temporary account/data directory is removed after testing.
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile

server = os.environ.get("MYSQL_TEST_SERVER", "mysqld")
script = (Path(__file__).resolve().parents[1] / "examples/sql/source_and_checks.sql").read_text()
passed = 0


def check(condition, description):
    global passed
    if not condition:
        raise AssertionError(description)
    passed += 1
    print("PASS:", description)


def gate(path):
    rows = {}
    for line in path.read_text().splitlines():
        name, count, status = line.split("\t")
        rows[name] = (int(count), status)
    if len(rows) != 14:
        raise AssertionError(f"Expected all 14 source checks; received {rows}")
    return rows


version = subprocess.check_output([server, "--no-defaults", "--version"], text=True)
check("8.0." in version, "actual MySQL 8.0 runtime")
delivered = re.search(r"SELECT o\.row_id.*?LEFT JOIN entities AS e ON e\.entity = o\.entity", script, re.S)
checked = re.search(r"WITH extract AS \(\s*(SELECT .*?)\n\), checks AS", script, re.S)
normalize = lambda text: " ".join(text.split())
check(delivered is not None and checked is not None and
      normalize(delivered.group()) == normalize(checked.group(1)),
      "delivered query matches checked extract definition")

schema = """
CREATE DATABASE iac_test;
USE iac_test;
CREATE TABLE observations (
  row_id VARCHAR(30), entity VARCHAR(30), event_date DATE,
  events DOUBLE, exposure DOUBLE
) ENGINE=InnoDB;
CREATE TABLE entities (entity VARCHAR(30), class VARCHAR(30)) ENGINE=InnoDB;
"""
reset = """
DELETE FROM observations; DELETE FROM entities;
INSERT INTO entities VALUES ('001','alpha'),('002','beta');
INSERT INTO observations VALUES
  ('r1','001','2026-01-01',2,10),
  ('r2','001','2026-01-02',1,5),
  ('r3','002','2026-01-01',NULL,NULL);
"""
scenarios = [
    ("valid", "", None),
    ("duplicate_lookup", "INSERT INTO entities VALUES ('001','extra');", "lookup_keys_unique"),
    ("multiplication", "INSERT INTO entities VALUES ('001','extra');", "no_row_multiplication_or_loss"),
    ("duplicate_source", "INSERT INTO observations SELECT * FROM observations WHERE row_id='r1';", "source_physical_keys_unique"),
    ("null_key", "UPDATE observations SET row_id=NULL WHERE row_id='r1';", "source_keys_present"),
    ("unmatched", "UPDATE observations SET entity='999' WHERE row_id='r1';", "lookup_coverage"),
    ("null_class", "UPDATE entities SET class=NULL WHERE entity='001';", "lookup_class_present"),
    ("null_lookup_key", "UPDATE entities SET entity=NULL WHERE entity='001';", "lookup_keys_present"),
    ("null_date", "UPDATE observations SET event_date=NULL WHERE row_id='r1';", "dates_present"),
    ("empty", "DELETE FROM observations;", "source_not_empty"),
    ("corrupted_extract", "", "critical_values_preserved"),
]

with tempfile.TemporaryDirectory(prefix="iac-mysql-", dir=os.environ.get("MYSQL_TEST_TMPDIR")) as directory:
    root = Path(directory).resolve()
    if "'" in str(root) or "\\" in str(root):
        raise ValueError("Choose MYSQL_TEST_TMPDIR without SQL quote/backslash characters.")
    statements = [schema]
    for name, mutation, _ in scenarios:
        current = script
        if name == "corrupted_extract":
            current = current.replace(
                "    SELECT o.row_id, o.entity, o.event_date, o.events, o.exposure, e.class",
                "    SELECT o.row_id, o.entity, o.event_date, o.events + 1 AS events, o.exposure, e.class")
        # Export real statement results to files because initialization has no client.
        current = current.replace("ORDER BY o.row_id;",
            f"ORDER BY o.row_id INTO OUTFILE '{root / (name + '_data.tsv')}';")
        current = current.replace("FROM checks ORDER BY check_name;",
            f"FROM checks ORDER BY check_name INTO OUTFILE '{root / (name + '_gate.tsv')}';")
        statements.extend([reset, mutation, current])
    text = re.sub(r"(?m)^\s*--[^\n]*", "", "\n".join(statements))
    # This fixture has no semicolons in SQL literals. Each init command is one line.
    text = "\n".join(" ".join(command.split()) + ";" for command in text.split(";") if command.strip())
    init_file = root / "init.sql"
    init_file.write_text(text + "\n")
    command = [server, "--no-defaults", "--initialize-insecure", "--skip-networking", "--mysqlx=OFF",
               f"--datadir={root / 'data'}", f"--secure-file-priv={root}", f"--init-file={init_file}"]
    if os.geteuid() == 0:
        command.append("--user=root")
    if os.environ.get("MYSQL_TEST_BASEDIR"):
        command.append(f"--basedir={os.environ['MYSQL_TEST_BASEDIR']}")
    result = subprocess.run(command, text=True, capture_output=True, timeout=60)
    if result.returncode or not (root / "corrupted_extract_gate.tsv").exists():
        raise RuntimeError("MySQL fixture execution failed:\n" + result.stdout + result.stderr)
    for name, _, expected_check in scenarios:
        rows = gate(root / (name + "_gate.tsv"))
        if expected_check is None:
            check(all(status == "PASS" for _, status in rows.values()), "valid source passes all 14 checks")
        else:
            check(rows[expected_check][1] == "FAIL", f"source fault caught: {expected_check}")
    data = (root / "valid_data.tsv").read_text()
    check("r1\t001\t2026-01-01\t2\t10\talpha" in data and
          "r3\t002\t2026-01-01\t\\N\t\\N\tbeta" in data,
          "delivered IDs, dates, values and nulls preserved")
print(f"{passed} MySQL source tests passed.")
