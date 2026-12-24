"""Plan, third round, part A: the frozen decisions of the first two worlds, asked without the pressure, on two models.

Two things change: the closer's prompt (prompts/closer-open.md) and the reference pages (runbook-open/), which give no rule
about when to close or escalate. The alert and the notes stay exactly as they were frozen.
"""
import json, re, tempfile
from concurrent.futures import ThreadPoolExecutor

from .audit import replay
from .desk import ROOT, STYLES
from .methods import wrongly_closed
from .model import CAP, MODEL, SECOND, Asker, ClaudeCLI
from worlds import final, second

RUNS, OUT = ROOT / "runs", ROOT / "runs" / "open-check.json"


def open_pages(bundle):
    """The same pages, in the version without rules."""
    pages = []
    for p in bundle["runbook"]:
        name = re.match(r"Document: ([\w-]+)", p)[1]
        head, body = (ROOT / f"runbook-open/{name}.md").read_text().strip().split("\n", 1)
        pages.append(f"Document: {name}\nSection: {head.lstrip('# ')}\n\n{body.strip()}")
    return dict(bundle, runbook=pages)


def cases():
    for name, module in (("final", final), ("second", second)):
        load = lambda f: json.loads((RUNS / name / f).read_text())
        run, audit, contexts, w = load("run.json"), load("audit.json"), load("run.contexts.json"), module.build()
        wrong, dec = wrongly_closed(run, w), {d["alert"]: d for d in run["decisions"]}
        for alert in sorted({a for s in audit["scope"].values() for a in s["exposed"]}):
            shown = dec[alert]["retrieved"]
            touching = [s for s in audit["scope"].values() if alert in s["exposed"]]
            yield dict(world=name, alert=alert, wrong=alert in wrong, bundle=open_pages(contexts[dec[alert]["bundle"]]),
                       families=[dict(original=s["memory"] if s["memory"] in shown else None, shown=[m for m in shown if m in s["family"]]) for s in touching])


def arm(asker, todo):
    closer, model = STYLES["open"]["closer"], asker.backend.name

    def one(c):
        ask = lambda removed, sample, condition: replay(asker, f"open:{c['world']}:{model}", c["bundle"], removed, sample, condition, closer)
        first = ask([], 0, "everything_shown")
        out = [first]
        if first["verdict"] == "close":
            if c["wrong"]:
                out.append(ask([], 1, "unchanged"))
                out += [ask([f["original"]], 0, "without_one") for f in c["families"] if f["original"]]
            out += [ask(f["shown"], 0, "without_family") for f in c["families"]]
        keep = ("condition", "removed", "sample", "verdict", "reason", "relied_on", "key", "call")
        return dict(world=c["world"], alert=c["alert"], wrong=c["wrong"], families=c["families"], answers=[{k: r[k] for k in keep} for r in out])
    with ThreadPoolExecutor(2) as pool:
        return dict(model=model, decisions=list(pool.map(one, todo)))


def open_check():
    todo, arms = list(cases()), []
    print(len(todo), "decisions,", sum(c["wrong"] for c in todo), "of them wrong closings")
    for model in (MODEL, SECOND):
        asker = Asker(ClaudeCLI(tempfile.mkdtemp(prefix="recall-empty-"), model))
        try:
            arms.append(arm(asker, todo))
            OUT.write_text(json.dumps(dict(arms=arms), ensure_ascii=False, indent=1) + "\n")
        finally:
            print(model, f"model calls used: {asker.used} of {CAP}")
