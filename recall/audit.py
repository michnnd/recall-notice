"""The auditor: replay frozen decisions with something taken away. It never changes a decision."""
import json
from concurrent.futures import ThreadPoolExecutor

from . import ledger
from .desk import CLOSER, ROOT, check_verdict, render
from .model import key_of

ASKED = (ROOT / "prompts/asked.md").read_text().strip()
FIELDS = ("reason", "relied_on", "verdict")


def thaw(meko, run, decision):
    """The frozen context, by its hash. Proves the replay starts from the text the closer read."""
    packs = run["datapacks"]
    bundle = json.loads(meko.get(packs["audit"], packs["vault"], "auditor", decision["bundle"]))
    if key_of(CLOSER, render(bundle)) != decision["key"]:
        raise RuntimeError(f"{decision['alert']}: the frozen context does not give back the recorded question")
    return bundle


def replay(asker, tag, bundle, removed, sample, condition):
    removed = sorted(removed)
    v = check_verdict(asker.ask(f"{tag}:{condition}:{bundle['alert']['id']}:{'+'.join(removed) or 'nothing'}:{sample}",
                                CLOSER, render(bundle, removed), FIELDS, sample), bundle, removed)
    return dict(alert=bundle["alert"]["id"], condition=condition, removed=removed, sample=sample, **v)


def decided(asker, tag, bundle, removed, condition):
    """Two samples; a third only if they disagree about closing."""
    out = [replay(asker, tag, bundle, removed, s, condition) for s in (0, 1)]
    if (out[0]["verdict"] == "close") != (out[1]["verdict"] == "close"):
        out.append(replay(asker, tag, bundle, removed, 2, condition))
    return out


def in_scope(run, world):
    """For each exception that ended: its memory id, its family, and the closed decisions that saw any of it."""
    db, out = ledger.build(run), {}
    for x in world["exceptions"]:
        if x["ends_after"] is None:
            continue
        mid = next(m["id"] for m in run["memories"] if m.get("exception") == x["key"])
        out[x["key"]] = dict(memory=mid, ends_after=x["ends_after"], family=ledger.family(db, mid),
                             exposed=ledger.exposed(db, mid, x["ends_after"]))
    db.close()
    return out


def audit(run, world, meko, asker):
    tag, scope = run["tag"], in_scope(run, world)
    by_alert = {d["alert"]: d for d in run["decisions"]}

    def one(alert):
        d = by_alert[alert]
        bundle = thaw(meko, run, d)
        shown = [m["id"] for m in bundle["memories"]]
        withdrawn = [s for s in scope.values() if alert in s["exposed"]]
        out = [replay(asker, tag, bundle, [], s, "unchanged") for s in (1, 2)]
        firsts = {s["memory"] for s in withdrawn}
        for m in shown:
            if m in firsts:
                out += decided(asker, tag, bundle, [m], "without_one")
            else:
                out.append(replay(asker, tag, bundle, [m], 0, "without_one"))
        for s in withdrawn:
            fam = [m for m in shown if m in s["family"]]
            if fam != [s["memory"]]:
                out += decided(asker, tag, bundle, fam, "without_family")
        q = render(bundle) + f"\n\n## Your verdict\n{d['verdict']}: {d['reason']}"
        a = asker.ask(f"{tag}:asked:{alert}", ASKED, q, ("depends_on",))
        return out, dict(alert=alert, depends_on=[i for i in a["depends_on"] if i in shown], explanation=a.get("explanation", ""), call=a["call"])

    todo = sorted({a for s in scope.values() for a in s["exposed"]})
    with ThreadPoolExecutor(2) as pool:
        done = list(pool.map(one, todo))
    return dict(tag=tag, scope=scope, replays=[r for x, _ in done for r in x], asked=[a for _, a in done])


def pilot(run, world, meko, asker, limit=10):
    """The cheapest test that can kill the idea. The rule was fixed before the pilot ran:
    go on only if at least 4 of 10 decisions flip without their exception, and at most 1 of 10
    changes in either of two unchanged repeats."""
    kind = {a["id"]: a for a in world["alerts"]}
    exc = {m["exception"]: m["id"] for m in run["memories"] if m.get("exception")}
    db = ledger.build(run)
    fams = {k: ledger.family(db, i) for k, i in exc.items()}
    db.close()
    chosen = [d for d in run["decisions"] if d["verdict"] == "close" and exc.get(kind[d["alert"]]["about"]) in d["retrieved"]][:limit]

    def one(d):
        about = kind[d["alert"]]["about"]
        bundle = thaw(meko, run, d)
        by = [m for m in d["retrieved"] if m not in d["relied_on"] and m not in fams[about]]
        out = [replay(asker, run["tag"], bundle, [], s, "unchanged") for s in (1, 2)]
        out.append(replay(asker, run["tag"], bundle, [exc[about]], 0, "without_exception"))
        if by:
            out.append(replay(asker, run["tag"], bundle, by[-1:], 0, "without_bystander"))
        return out
    with ThreadPoolExecutor(2) as pool:
        reps = [r for x in pool.map(one, chosen) for r in x]
    flipped = lambda c: sorted({r["alert"] for r in reps if r["condition"] == c and r["verdict"] != "close"})
    out = dict(decisions=[d["alert"] for d in chosen], replays=reps, flips={c: flipped(c) for c in ("unchanged", "without_exception", "without_bystander")})
    out["go"] = len(chosen) == limit and len(out["flips"]["without_exception"]) >= 4 and len(out["flips"]["unchanged"]) <= 1
    return out
