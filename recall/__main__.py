"""python3 -m recall <command>

Without a model, on your own local Meko:
  restore [world]          put a recorded run back into Meko, from the recorded answers (world: first, second, third)
  explain <world> <alert>  one decision, step by step, read from its trace in Meko
  notice <world>           the recall notice, built from Meko alone
  dry-run                  the whole thing with a fake model

Without a model and without Meko:
  report                   compute the results and the page data from the records in runs/

How the runs were made (these ask the model, and stop at the call limit):
  third                    the third run: desk, audit, recall
  open-check               the same frozen decisions with the open prompt, on two models
  export <world>           read a run back from Meko into runs/
"""
import json, sys, tempfile, time
from pathlib import Path

from worlds import final, second, third
from .audit import audit, only_family, recall
from .desk import ROOT, run_desk
from .meko import Meko, MekoError
from .model import CAP, LOG, SECOND, Asker, ClaudeCLI, FakeModel, Recorded
from .notice import as_text, explain, from_meko
from .trace import NoRun, find, thaw
from .desk import STYLES

RUNS = ROOT / "runs"
WORLDS = dict(first=(final, "strict", "full"), second=(second, "strict", "short"), third=(third, "open", "single"))


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")
    print("wrote", path.relative_to(ROOT))


def everything(name, meko, asker, tag, recorded=None, again=None):
    """Desk, audit, recall. A desk already in Meko is left alone."""
    world, style, repeats = WORLDS[name]
    w = world.build()
    try:
        find(meko, tag)
    except NoRun:
        run_desk(w, meko, asker, tag, style, extra=w.get("ordinary", ()), recorded=recorded)
    audit(meko, tag, w, asker, style, repeats)
    if style == "strict":
        only_family(meko, tag, asker)
    if name != "second":  # the second world was never recalled, so there is nothing recorded to restore
        recall(meko, tag, w, asker, style, recorded=again)


def export(meko, name):
    """Everything Meko holds about a run, with each frozen context checked against its hash and the recorded question."""
    run, a, _ = from_meko(meko, name)
    closer = STYLES[WORLDS[name][1]]["closer"]
    save(RUNS / "meko" / f"{name}.json", dict(run=run, audit=a, contexts={d["bundle"]: thaw(meko, run, d, closer) for d in run["decisions"]}))


def main():
    cmd, *args = sys.argv[1:] or [""]
    if cmd == "report":
        from .report import report
        return report()
    if cmd not in ("restore", "explain", "notice", "dry-run", "third", "open-check", "export") or (args and cmd != "dry-run" and args[0] not in WORLDS):
        return print(__doc__)
    if cmd == "open-check":
        from .opencheck import open_check
        return open_check()
    meko = Meko()
    if cmd == "dry-run":
        with tempfile.TemporaryDirectory() as t:
            asker, tag = Asker(FakeModel(), log=Path(t) / "calls.jsonl"), f"dry-{int(time.time())}"
            everything("third", meko, asker, tag)
            print(as_text(from_meko(meko, tag)[2]))
            print(f"{asker.used} fake answers. Nothing here is a result; it shows that your Meko works.")
        return
    name = args[0] if args else "first"
    if cmd == "restore":
        from .restore import recorded
        desk, again = recorded(name, WORLDS[name][1])
        everything(name, meko, Asker(Recorded(), cap=10 ** 9, readonly=True), name, desk, again)
        same = [d["meko_log"]["same_today"] for d in from_meko(meko, name)[0]["decisions"]]
        print(f"{sum(same)} of {len(same)} look-ups came back exactly as recorded; for the others the recorded context was used.")
        print(f"The {name} run is in your Meko. Now try: python3 -m recall explain {name} A-503")
    elif cmd == "explain":
        run, a, _ = from_meko(meko, name)
        print(explain(run, a, args[1] if len(args) > 1 else "A-503"))
    elif cmd == "notice":
        print(as_text(from_meko(meko, name)[2]))
    elif cmd == "export":
        export(meko, name)
    elif cmd == "third":
        asker = Asker(ClaudeCLI(tempfile.mkdtemp(prefix="recall-empty-")))
        try:
            everything("third", meko, asker, "third")
        finally:
            print(f"model calls used: {asker.used} of {CAP} (log: {LOG.relative_to(ROOT)})")


try:
    main()
except (MekoError, NoRun) as e:
    sys.exit(str(e))
