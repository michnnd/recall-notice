"""python3 -m recall <command>

  pilot      the stop-or-go test on the pilot world
  desk       the recorded world: 36 alerts, 5 shifts
  audit      replay every exposed decision
  never      the same world, with the three ended memories never written
  repair     withdraw the families, store the corrections, ask again about the recalled alerts
  second     the second world: desk, then a shorter audit
  only       keep only the family, for each decision that flipped (both worlds)
  export     copy the frozen contexts out of Meko into runs/, checked against their hashes
  report     compute the results and the page data from the raw records (no model, no Meko)
  dry-run    desk + audit with the fake model, in a temporary folder
"""
import json, sys, tempfile, time
from pathlib import Path

from worlds import final, second, pilot as pilot_world
from .audit import audit, only_family, pilot, repair, thaw
from .desk import ROOT, run_desk
from .meko import Meko
from .methods import choose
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
    if cmd not in ("pilot", "desk", "audit", "never", "repair", "second", "only", "export", "dry-run"):
        return print(__doc__)
    meko = Meko()
    if cmd == "dry-run":
        with tempfile.TemporaryDirectory() as t:
            asker = Asker(FakeModel(), log=Path(t) / "calls.jsonl")
            w = final.build()
            run = run_desk(w, meko, asker, f"dry-{int(time.time())}")
            a = audit(run, w, meko, asker)
            fixed = repair(run, w, meko, asker, choose(run, w, a))
            print(f"{len(fixed['withdrawn'])} memories withdrawn, {len(fixed['proposals'])} decisions proposed for reopening")
            print(f"{len(run['decisions'])} decisions, {len(a['asked'])} audited, {len(a['replays'])} replays, {asker.used} fake calls")
        return
    if cmd == "export":
        for name in ("pilot/run", "final/run", "final/never", "second/run"):
            run = load(f"{name}.json")
            save(RUNS / f"{name}.contexts.json", {d["bundle"]: thaw(meko, run, d) for d in run["decisions"]})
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
        elif cmd == "repair":
            w, run = final.build(), load("final/run.json")
            save(RUNS / "final" / "repair.json", repair(run, w, meko, asker, choose(run, w, load("final/audit.json"))))
        elif cmd == "second":
            w, f = second.build(), RUNS / "second" / "run.json"
            run = load("second/run.json") if f.exists() else run_desk(w, meko, asker, "second")
            save(f, run)
            save(RUNS / "second" / "audit.json", audit(run, w, meko, asker, short=True))
        elif cmd == "only":
            for name, w in (("final", final.build()), ("second", second.build())):
                run = load(f"{name}/run.json")
                save(RUNS / name / "only_family.json", only_family(run, w, meko, asker, choose(run, w, load(f"{name}/audit.json"))))
    finally:
        print(f"model calls used: {asker.used} of {CAP} (log: {LOG.relative_to(ROOT)})")


main()
