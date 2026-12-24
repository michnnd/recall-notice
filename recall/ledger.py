"""The audit ledger: a small SQL database built from a recorded run."""
import sqlite3
from pathlib import Path

SQL = Path(__file__).resolve().parent.parent / "sql"


def rows(run):
    """The ledger's rows, table by table."""
    mem = [(m["id"], m["week"], m["by"], m["role"], m.get("exception"), m["text"], m["meko_id"]) for m in run["memories"]]
    known = {m["id"] for m in run["memories"]}
    parents = [(m["id"], p) for m in run["memories"] for p in m.get("parents", []) if p in known and p != m["id"]]
    dec = [(d["alert"], d["shift"], d["verdict"], d["reason"], d["bundle"]) for d in run["decisions"]]
    exp = [(d["alert"], m, i + 1, int(m in d["relied_on"])) for d in run["decisions"] for i, m in enumerate(d["retrieved"])]
    return dict(memory=mem, memory_parent=parents, decision=dec, exposure=exp)


def build(run, path=":memory:"):
    db = sqlite3.connect(path)
    db.executescript((SQL / "schema.sql").read_text())
    for table, data in rows(run).items():
        if data:
            db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(data[0]))})", data)
    db.commit()
    return db


def family(db, memory):
    """{memory id: steps from the first one}, the first one included."""
    return dict(db.execute((SQL / "family.sql").read_text(), dict(memory=memory)).fetchall())


def exposed(db, memory, after_shift):
    return [r[0] for r in db.execute((SQL / "exposed.sql").read_text(), dict(memory=memory, shift=after_shift))]
