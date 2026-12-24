"""Put a recorded run back into a local Meko without asking a model anything.

The searches really run, so Meko's own log is real, but the desk is handed the recorded context, and every answer comes from
runs/calls.jsonl. A question that is not in that log stops the restore: nothing is ever filled in.
"""
import json

from .desk import ROOT, STYLES, render
from .model import key_of

RUNS = ROOT / "runs"


def recorded(name, style):
    """{alert: context} for the desk, and the same for the look-ups after the recall."""
    load = lambda p: json.loads((RUNS / p).read_text())
    if name == "third":
        d = load("meko/third.json")
        run, contexts, again, rows = d["run"], d["contexts"], d["audit"]["again"], [s["row"] for s in d["audit"]["steps"] if s["step"] == "correct"]
    else:
        folder = dict(first="final", second="second")[name]
        run, contexts = load(f"{folder}/run.json"), load(f"{folder}/run.contexts.json")
        fixed = load(f"{folder}/repair.json") if (RUNS / folder / "repair.json").exists() else dict(proposals=[], corrections=[])
        again, rows = fixed["proposals"], fixed["corrections"]
    desk = {d["alert"]: contexts[d["bundle"]] for d in run["decisions"]}
    mem = {m["id"]: {k: m[k] for k in ("id", "week", "by", "text")} for m in [*run["memories"], *rows]}
    after = {}
    for r in again:
        b = dict(desk[r["alert"]], memories=[mem[i] for i in r["retrieved"]])
        if "question" in r:  # the search after the recall may have found other pages, or none
            pages = r["question"].split("## Runbook pages\n")[1].split("\n## Shared memory notes")[0].strip()
            b["runbook"] = [pages] if pages else []
        if key_of(STYLES[style]["closer"], render(b)) != r["key"]:
            raise RuntimeError(f"{r['alert']}: the look-up after the recall cannot be rebuilt from the record")
        after[r["alert"]] = b
    return desk, after
