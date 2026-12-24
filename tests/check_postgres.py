"""Optional: run the ledger's SQL on a Postgres server and compare with SQLite.

  RECALL_PG="host=/path/to/socket dbname=postgres" python3 tests/check_postgres.py

For every outdated memory of the three runs, the family and the decisions that saw it must be the same from Postgres and from SQLite.
Uses the psql command, so no Python driver is needed. Works in a schema of its own and removes it.
"""
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from recall import ledger
from recall.trace import scope


def psql(sql, **values):
    args = [x for k, v in values.items() for x in ("-v", f"{k}={v}")]
    r = subprocess.run(["psql", os.environ["RECALL_PG"], "-qAt", "-F", "\t", "-v", "ON_ERROR_STOP=1", *args], input=sql, capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise SystemExit(r.stderr)
    return [l.split("\t") for l in r.stdout.splitlines()]


lit = lambda v: "NULL" if v is None else str(v) if isinstance(v, int) else "'" + v.replace("'", "''") + "'"
at = "SET search_path TO recall_check;\n"
print("server:", psql("SHOW server_version;")[0][0])
for name in ("first", "second", "third"):
    d = json.loads((ROOT / f"runs/meko/{name}.json").read_text())
    run, recorded = d["run"], d["audit"]["scope"]
    sql = "DROP SCHEMA IF EXISTS recall_check CASCADE; CREATE SCHEMA recall_check;\n" + at + (ledger.SQL / "schema.sql").read_text()
    for table, data in ledger.rows(run).items():
        sql += "".join(f"INSERT INTO {table} VALUES ({', '.join(map(lit, r))});\n" for r in data)
    psql(sql)
    for key, s in scope(run, d["audit"]["requests"]).items():
        fam = psql(at + (ledger.SQL / "family.sql").read_text().replace(":memory", ":'memory'"), memory=s["memory"])
        exp = psql(at + (ledger.SQL / "exposed.sql").read_text().replace(":memory", ":'memory'"), memory=s["memory"], shift=s["ends_after"])
        assert {i: int(d) for i, d in fam} == s["family"], (key, fam)
        assert [r[0] for r in exp] == s["exposed"], (key, exp)
        assert (s["family"], s["exposed"]) == (recorded[key]["family"], recorded[key]["exposed"]), key  # and the same as the audit in Meko
        print(f"{name} {key}: {len(fam)} in the family, {len(exp)} decisions exposed, same on both")
psql("DROP SCHEMA recall_check CASCADE;")
