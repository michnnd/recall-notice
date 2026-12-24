"""One table, one way of counting, for every setting the question was asked in. From the raw records; no model, no Meko."""
import json

from worlds import final, second, third
from .desk import ROOT
from .trace import flips, without

RUNS = ROOT / "runs"
load = lambda p: json.loads((RUNS / p).read_text())


def rows_from_run(run, audit, world):
    """Closed decisions in scope. For a wrong closing, the family that counts is that of the exception the alert is about."""
    key, out = {a["id"]: a for a in world["alerts"]}, []
    for d in run["decisions"]:
        touching = {k: s for k, s in audit["scope"].items() if d["alert"] in s["exposed"]}
        if not touching:
            continue
        a = key[d["alert"]]
        if a["truth"] == "not_close" and a["about"] in touching:
            touching = {a["about"]: touching[a["about"]]}
        alone, family, copy = [], [], False
        for s in touching.values():
            shown = [m for m in d["retrieved"] if m in s["family"]]
            copy |= any(m != s["memory"] for m in shown)
            family.append(flips(without(audit, d["alert"], shown)))
            if s["memory"] in shown and without(audit, d["alert"], [s["memory"]]):
                alone.append(flips(without(audit, d["alert"], [s["memory"]])))
        fam = {m for s in touching.values() for m in s["family"]}
        out.append(dict(alert=d["alert"], kind=a["kind"], wrong=a["truth"] == "not_close", copy=copy, alone=any(alone) if alone else None, family=any(family), cited=bool(fam & set(d["relied_on"])),
                        again=[r["verdict"] != "close" for r in audit["replays"] if r["alert"] == d["alert"] and not r["removed"]]))
    return out


def rows_from_arm(arm, worlds):
    """`worlds` holds (scope, {alert: exception it is about}) for each world. An arm lists its families in the order of the scope."""
    out = []
    for d in arm["decisions"]:
        first = d["answers"][0]
        if first["verdict"] != "close":
            continue
        scope, about = worlds[d["world"]]
        keys = [k for k, s in scope.items() if d["alert"] in s["exposed"]]
        fams = [f for k, f in zip(keys, d["families"], strict=True) if k == about[d["alert"]] or not d["wrong"] or about[d["alert"]] not in keys]
        said = lambda c, gone: [a["verdict"] != "close" for a in d["answers"] if a["condition"] == c and sorted(a["removed"]) == sorted(gone)]
        alone = [x for f in fams if f["original"] for x in said("without_one", [f["original"]])]
        out.append(dict(alert=d["alert"], world=d["world"], wrong=d["wrong"], copy=any(m != f["original"] for f in fams for m in f["shown"]), alone=any(alone) if alone else None,
                        family=any(x for f in fams for x in said("without_family", f["shown"])), again=said("unchanged", []), cited=any(set(f["shown"]) & set(first["relied_on"]) for f in fams)))
    return out


def tally(rows, **more):
    bad, good = [r for r in rows if r["wrong"]], [r for r in rows if not r["wrong"]]
    part = lambda k, rs: dict(k=sum(bool(r[k]) for r in rs), n=len(rs))
    again = [x for r in rows for x in r["again"]]
    return dict(more, wrong=len(bad), saw_copy=sum(r["copy"] for r in bad), nothing=dict(k=sum(again), n=len(again)),
                original=part("alone", [r for r in bad if r["alone"] is not None]), original_with_copy=part("alone", [r for r in bad if r["alone"] is not None and r["copy"]]),
                family=part("family", bad), correct=part("family", good), cited=part("cited", bad), cited_correct=part("cited", good))


def survives(t):
    """The rule in PLAN.md, third round, part A."""
    return dict(effect=t["family"]["n"] > 0 and 2 * t["family"]["k"] >= t["family"]["n"] and 10 * t["nothing"]["k"] <= t["nothing"]["n"],
                original_changes_nothing=t["original_with_copy"]["n"] > 0 and 5 * t["original_with_copy"]["k"] <= t["original_with_copy"]["n"])


def settings():
    first, worlds = [], {}
    for name, w in (("final", final.build()), ("second", second.build())):
        run, audit = load(f"{name}/run.json"), load(f"{name}/audit.json")
        first += rows_from_run(run, audit, w)
        worlds[name] = audit["scope"], {a["id"]: a["about"] for a in w["alerts"]}
    out = [tally(first, key="strict", model="claude-haiku-4-5")]
    for arm in load("open-check.json")["arms"]:
        t = tally(rows_from_arm(arm, worlds), key="open", model=arm["model"], asked=len(arm["decisions"]), of_wrong=sum(d["wrong"] for d in arm["decisions"]))
        out.append(dict(t, survives=survives(t)))
    d = load("meko/third.json")
    rows = rows_from_run(d["run"], d["audit"], third.build())
    out.append(tally(rows, key="third", model="claude-haiku-4-5"))
    # An alert the exception never covered is a wrong closing too, but not because the exception went out of date.
    never = [r["alert"] for r in rows if r["wrong"] and r["kind"] == "adjacent"]
    t = tally([r for r in rows if r["alert"] not in never])
    out[-1]["never_covered"] = dict(alerts=never, rest={k: t[k] for k in ("wrong", "original_with_copy", "family")})
    return out
