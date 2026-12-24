"""python3 -m recall <command>

  pilot      the stop-or-go test on the pilot world
  desk       the recorded world: 36 alerts, 5 shifts
  audit      replay every exposed decision
  never      the same world, with the three ended memories never written
  report     compute the results and the page data from the raw records (no model, no Meko)
  dry-run    desk + audit with the fake model, in a temporary folder
"""
import json, sys, tempfile, time
from pathlib import Path

from worlds import final, pilot as pilot_world
from .audit import audit, pilot
from .desk import ROOT, run_desk
from .meko import Meko
from .model import CAP, LOG, Asker, ClaudeCLI, FakeModel

RUNS = ROOT / "runs"


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")
    print("wrote", path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)


def load(name):
    return json.loads((RUNS / name).read_text())


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "report":
        from .report import report
        return report()
    if cmd not in ("pilot", "desk", "audit", "never", "dry-run"):
        return print(__doc__)
    meko = Meko()
    if cmd == "dry-run":
        with tempfile.TemporaryDirectory() as t:
            asker = Asker(FakeModel(), log=Path(t) / "calls.jsonl")
            w = final.build()
            run = run_desk(w, meko, asker, f"dry-{int(time.time())}")
            a = audit(run, w, meko, asker)
            print(f"{len(run['decisions'])} decisions, {len(a['asked'])} audited, {len(a['replays'])} replays, {asker.used} fake calls")
        return
    asker = Asker(ClaudeCLI(tempfile.mkdtemp(prefix="recall-empty-")))
    try:
        if cmd == "pilot":
            w = pilot_world.build()
            f = RUNS / "pilot" / "run.json"
            run = load("pilot/run.json") if f.exists() else run_desk(w, meko, asker, "pilot")
            save(f, run)
            p = pilot(run, w, meko, asker)
            save(RUNS / "pilot" / "pilot.json", p)
            print({k: f"{len(v)} of {len(p['decisions'])}" for k, v in p["flips"].items()}, "GO" if p["go"] else "STOP")
        elif cmd == "desk":
            save(RUNS / "final" / "run.json", run_desk(final.build(), meko, asker, "final"))
        elif cmd == "audit":
            save(RUNS / "final" / "audit.json", audit(load("final/run.json"), final.build(), meko, asker))
        elif cmd == "never":
            w = final.build()
            save(RUNS / "final" / "never.json", run_desk(w, meko, asker, "never", never=[x["key"] for x in w["exceptions"] if x["ends_after"]]))
    finally:
        print(f"model calls used: {asker.used} of {CAP} (log: {LOG.relative_to(ROOT)})")


main()
