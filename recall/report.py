"""Every number in results/ and on the page is computed here from the records in runs/. No model, no Meko."""
import hashlib, json, math
from collections import Counter

from worlds import final, second, pilot as pilot_world
from . import ledger
from .desk import CLOSER, ROOT, canonical, render
from .methods import ORDER, choose, compare, flips, score, wrongly_closed
from .model import CAP, key_of

RUNS = ROOT / "runs"
LABEL = dict(same_name="Same name in the alert", looked_up="Looked up", cited="Cited", asked="Asked afterwards", replayed="Replayed without the memory",
             looked_up_family="Looked up, whole family", cited_family="Cited, whole family", asked_family="Asked, whole family", replayed_family="Replayed without the whole family")
KIND = dict(covered="exception still true", leaned="exception had ended", independent="exception had ended, but a verified record explains it",
            adjacent="never covered by the exception", valid="another exception, still true", evidence="runbook rule and facts in the alert", threat="nothing explains it")


def load(name):
    return json.loads((RUNS / name).read_text())


def wilson(k, n, z=1.96):
    if not n:
        return [0, 0]
    p, d = k / n, 1 + z * z / n
    m, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * max(0, m - h), 1), round(100 * min(1, m + h), 1)]


def rate(k, n):
    return dict(k=k, n=n, ci=wilson(k, n))


def check_contexts(run, contexts):
    """Each frozen context matches its hash and gives back the exact question that was asked."""
    for d in run["decisions"]:
        b = contexts[d["bundle"]]
        if hashlib.sha256(canonical(b)).hexdigest() != d["bundle"] or key_of(CLOSER, render(b)) != d["key"]:
            raise RuntimeError(f"{d['alert']}: the frozen context does not match")
    return len(run["decisions"])


def controls(run, audit):
    """Flip rates per question asked, by what was taken out."""
    ended = {s["memory"] for s in audit["scope"].values()}
    fams = set().union(*(s["family"] for s in audit["scope"].values()))
    cited = {d["alert"]: set(d["relied_on"]) for d in run["decisions"]}
    c = {k: Counter() for k in ("nothing", "unrelated", "cited_still_true", "copy_only", "ended_only", "family")}
    for r in audit["replays"]:
        gone = set(r["removed"])
        if not gone:
            group = "nothing"
        elif r["condition"] == "without_family":
            group = "family"
        elif gone <= ended:
            group = "ended_only"
        elif gone <= fams:
            group = "copy_only"
        else:
            group = "cited_still_true" if gone & cited[r["alert"]] else "unrelated"
        c[group]["n"] += 1
        c[group]["k"] += r["verdict"] != "close"
    return {k: rate(v["k"], v["n"]) for k, v in c.items()}


def by_kind(run, world, audit):
    """For each kind of alert closed after an ending: how many, and how many each method would reopen."""
    kind, late = {a["id"]: a["kind"] for a in world["alerts"]}, sorted({a for s in audit["scope"].values() for a in s["exposed"]})
    table = compare(run, world, audit)
    out = {}
    for a in late:
        row = out.setdefault(kind[a], dict(n=0, **{m: 0 for m in ORDER}))
        row["n"] += 1
        for m in ORDER:
            row[m] += a in table[m]["picked"]
    return out


def lineage(run, world, audit):
    """Notes that name an ended memory's subject but were not traced to it, and traced notes that do not name it."""
    names = {x["key"]: x.get("name") for x in world["exceptions"]}
    notes = [m for m in run["memories"] if m["role"] == "note"]
    named, traced = {}, {}
    for key, s in audit["scope"].items():
        named[key] = [m["id"] for m in notes if names[key].lower() in m["text"].lower()]
        traced[key] = [m for m in s["family"] if m != s["memory"]]
    return dict(notes=len(notes), traced=sum(map(len, traced.values())), untraced={k: sorted(set(named[k]) - set(traced[k])) for k in named},
                unnamed={k: sorted(set(traced[k]) - set(named[k])) for k in named})


def world_result(name, world):
    run, audit = load(f"{name}/run.json"), load(f"{name}/audit.json")
    contexts = load(f"{name}/run.contexts.json")
    truth = {a["id"]: a["truth"] for a in world["alerts"]}
    exposed = sorted({a for s in audit["scope"].values() for a in s["exposed"]})
    table, picks = compare(run, world, audit), choose(run, world, audit)
    fam_calls = Counter(r["alert"] for r in audit["replays"] if r["condition"] == "without_family")
    for r in audit["replays"]:  # a family of one is the same question as the memory alone
        if r["condition"] == "without_one" and not fam_calls.get(r["alert"]) and r["removed"][0] in {s["memory"] for s in audit["scope"].values()}:
            fam_calls[r["alert"]] += 1
    short = set(table["cited_family"]["picked"])
    both = score({k: dict.fromkeys(set(v["cited_family"]) & set(v["replayed_family"])) for k, v in picks.items()}, wrongly_closed(run, world))
    only = load(f"{name}/only_family.json")
    return dict(
        alerts=len(run["decisions"]), contexts_checked=check_contexts(run, contexts),
        closed=sum(d["verdict"] == "close" for d in run["decisions"]),
        right=sum((d["verdict"] == "close") == (truth[d["alert"]] == "close") for d in run["decisions"]),
        exposed=exposed, wrong=wrongly_closed(run, world), methods=table, by_kind=by_kind(run, world, audit), controls=controls(run, audit),
        only_family=rate(sum(r["verdict"] == "close" for r in only), len(only)), lineage=lineage(run, world, audit),
        cost=dict(asked=len(audit["asked"]), replayed_family=sum(fam_calls.values()), cite_then_replay=sum(n for a, n in fam_calls.items() if a in short)),
        cite_then_replay=both)


def never_result(world):
    run, never = load("final/run.json"), load("final/never.json")
    check_contexts(never, load("final/never.contexts.json"))
    after = {d["alert"]: d for d in never["decisions"]}
    end = min(x["ends_after"] for x in world["exceptions"] if x["ends_after"])
    changed = [d["alert"] for d in run["decisions"] if (d["verdict"] == "close") != (after[d["alert"]]["verdict"] == "close")]
    ends = {x["key"]: x["ends_after"] for x in world["exceptions"]}
    about = {a["id"]: ends.get(a["about"]) for a in world["alerts"]}
    late = [a for a in changed if about[a] and next(d["shift"] for d in run["decisions"] if d["alert"] == a) > about[a]]
    return dict(changed=changed, changed_after_ending=late, same_question=sum(d["key"] == after[d["alert"]]["key"] for d in run["decisions"]), of=len(run["decisions"]))


def report():
    w1, w2 = final.build(), second.build()
    pilot, calls = load("pilot/pilot.json"), [json.loads(l) for l in (RUNS / "calls.jsonl").read_text().splitlines()]
    R = dict(pilot=dict(n=len(pilot["decisions"]), flips={k: len(v) for k, v in pilot["flips"].items()}, unchanged_repeats=sum(r["condition"] == "unchanged" for r in pilot["replays"]), go=pilot["go"]),
             first=world_result("final", w1), second=world_result("second", w2), never=never_result(w1))
    rep = load("final/repair.json")
    R["repair"] = dict(withdrawn=len(rep["withdrawn"]), corrections=len(rep["corrections"]), asked=len(rep["proposals"]),
                       not_closed=sum(p["verdict"] != "close" for p in rep["proposals"]),
                       withdrawn_seen_again=sum(bool(set(p["retrieved"]) & set(rep["withdrawn"])) for p in rep["proposals"]))
    R["calls"] = dict(total=len(calls), cap=CAP, unusable=sum(not c["ok"] for c in calls if not c["purpose"].startswith("setup")), setup=sum(c["purpose"].startswith("setup") for c in calls),
                      models=sorted({m for c in calls for m in c["models"]}), tokens_in=sum(c["tokens_in"] for c in calls), tokens_out=sum(c["tokens_out"] for c in calls))
    R["store"] = load("final/run.json")["memory_store"]
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/results.json").write_text(json.dumps(R, ensure_ascii=False, indent=1) + "\n")
    (ROOT / "results/RESULTS.md").write_text(markdown(R))
    page = dict(results=R, labels=LABEL, kinds=KIND, prompt=CLOSER, worlds=[page_world("final", w1, rep), page_world("second", w2, None)])
    (ROOT / "site/data.js").write_text("window.RECALL = " + json.dumps(page, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print("wrote results/results.json, results/RESULTS.md, site/data.js")
    return R


def page_world(name, world, rep):
    run, audit, contexts = load(f"{name}/run.json"), load(f"{name}/audit.json"), load(f"{name}/run.contexts.json")
    key = {a["id"]: a for a in world["alerts"]}
    asked = {a["alert"]: a["depends_on"] for a in audit["asked"]}
    replays = {}
    for r in audit["replays"] + load(f"{name}/only_family.json"):
        slot = replays.setdefault(r["alert"], {}).setdefault("+".join(sorted(r["removed"])), {})
        slot[r["sample"]] = [r["verdict"], r["reason"]]
    ended = {x["key"]: x for x in world["exceptions"] if x["ends_after"]}
    return dict(
        name=name, shifts=world["shifts"],
        memories={m["id"]: dict(text=m["text"], week=m["week"], by=m["by"], role=m["role"], parents=m.get("parents", []), based_on=m.get("based_on", [])) for m in run["memories"]},
        ended=[dict(key=k, name=x["name"], after=x["ends_after"], why=x["ended"], memory=audit["scope"][k]["memory"], family=audit["scope"][k]["family"]) for k, x in ended.items()],
        picks=choose(run, world, audit),
        decisions=[dict(id=d["alert"], shift=d["shift"], title=key[d["alert"]]["title"], detail=key[d["alert"]]["detail"], runbook=contexts[d["bundle"]]["runbook"],
                        verdict=d["verdict"], reason=d["reason"], notes=d["retrieved"], cited=d["relied_on"], asked=asked.get(d["alert"]), hash=d["bundle"],
                        frozen=canonical(contexts[d["bundle"]]).decode(), kind=key[d["alert"]]["kind"], truth=key[d["alert"]]["truth"], why=key[d["alert"]]["why"],
                        replays={k: [v[i] for i in sorted(v)] for k, v in replays.get(d["alert"], {}).items()}) for d in run["decisions"]],
        repair=rep and dict(corrections=rep["corrections"], proposals=[{k: p[k] for k in ("alert", "verdict", "reason")} for p in rep["proposals"]]))


def markdown(R):
    f, s, n = R["first"], R["second"], R["never"]
    frac = lambda r: f"{r['k']} of {r['n']}"
    ci = lambda r: f"{r['ci'][0]:g} to {r['ci'][1]:g}%"
    add = lambda a, b: rate(a["k"] + b["k"], a["n"] + b["n"])
    both = {k: add(f["controls"][k], s["controls"][k]) for k in f["controls"]}
    out = ["# Results", "", "Generated by `python3 -m recall report` from the raw records in `runs/`. Do not edit by hand.", "",
           f"Model: `{R['calls']['models'][0]}` through the Claude Code command line. Memory: {R['store']}. "
           f"{R['calls']['total']} model calls in all, of {R['calls']['cap']} allowed; {R['calls']['unusable']} answers could not be used.", "",
           "## The short version", ""]
    wrong, m = len(f["wrong"]) + len(s["wrong"]), lambda k, x: len(f["methods"][k][x]) + len(s["methods"][k][x])
    out += [f"- After an exception ended, the agents wrongly closed **{wrong}** alerts because of it ({len(f['wrong'])} in the first world, {len(s['wrong'])} in the second).",
            f"- Taking out **the ended memory alone** changed **{m('replayed', 'found')} of {wrong}**. Later notes had copied it, and any copy was enough.",
            f"- Taking out **the memory and every note written from it** changed **{m('replayed_family', 'found')} of {wrong}**, and none of the {len(f['exposed']) + len(s['exposed']) - wrong} correct closings that had seen the same notes.",
            f"- With **nothing taken out**, {frac(both['nothing'])} repeats changed.",
            f"- **Going by citations did nearly as well for free:** it also found {m('cited_family', 'found')} of {wrong}, and would have reopened {m('cited_family', 'needless')} correct decisions for nothing. "
            f"The replay's advantage rests on those {m('cited_family', 'needless')} decisions.", "",
            "## 1. The stop-or-go test (pilot world)", "",
            f"Rule fixed beforehand: at least 4 of 10 change without the exception, at most 1 of 10 with nothing taken out.", "",
            "| Taken out | Decisions no longer closed |", "|---|---|",
            f"| The exception | {R['pilot']['flips']['without_exception']} of {R['pilot']['n']} |",
            f"| One uncited note | {R['pilot']['flips']['without_bystander']} of {R['pilot']['n']} |",
            f"| Nothing ({R['pilot']['unchanged_repeats']} repeats) | {R['pilot']['flips']['unchanged']} of {R['pilot']['n']} |", "",
            "In the pilot few copies existed yet, so one memory was often all there was. The first recorded world showed that this does not last.", "",
            "## 2. What changes a verdict", "", "Each row counts single questions asked again about decisions that had been closed. 95% intervals are Wilson intervals; questions about the same decision are not independent, so read them as a rough guide.", "",
            "| Taken out | First world | Second world | Together | 95% interval |", "|---|---|---|---|---|"]
    names = dict(nothing="Nothing", unrelated="One note the closer did not cite, from outside the ended families", copy_only="One copy of an ended memory", ended_only="An ended memory, alone",
                 family="Every family note shown (the ended memory, its copies)", cited_still_true="One note the closer cited that is still true")
    for k, label in names.items():
        cell = lambda r: frac(r) if r["n"] else "not run"
        out.append(f"| {label} | {cell(f['controls'][k])} | {cell(s['controls'][k])} | {cell(both[k])} | {ci(both[k])} |")
    of = add(f["only_family"], s["only_family"])
    out += ["", f"The family row includes decisions that only happened to see the family and had another good reason to close. Section 3 separates them.", "",
            f"**The opposite test** (thought of after the results were known): for the {of['n']} decisions that flipped, keep the family and take out every other note. {frac(of)} were closed again. So the change is not just from having fewer notes.", "",
            "## 3. Which decisions to reopen", "",
            "Same date limit for every method. *Found* are decisions the answer key says should not have been closed. *Needless* are correct closings that would be reopened.", "",
            f"| Method | First world: found of {len(f['wrong'])} | needless | Second world: found of {len(s['wrong'])} | needless |", "|---|---|---|---|---|"]
    for k in ORDER:
        a, b = f["methods"][k], s["methods"][k]
        out.append(f"| {LABEL[k]} | {len(a['found'])} | {len(a['needless'])} | {len(b['found'])} | {len(b['needless'])} |")
    out += ["", "By kind of alert, for closed decisions that saw an ended memory or its family (both worlds):", "",
            "| Kind of alert | Closed | Looked up, family | Cited, family | Asked, family | Replayed, family |", "|---|---|---|---|---|---|"]
    for k in ("leaned", "independent", "adjacent", "valid", "evidence"):
        rows = [w["by_kind"][k] for w in (f, s) if k in w["by_kind"]]
        if rows:
            t = lambda c: sum(r[c] for r in rows)
            out.append(f"| {KIND[k]} | {t('n')} | {t('looked_up_family')} | {t('cited_family')} | {t('asked_family')} | {t('replayed_family')} |")
    ok = len(s["methods"]["cited_family"]["needless"]) >= 1 and len(s["methods"]["replayed_family"]["needless"]) < len(s["methods"]["cited_family"]["needless"]) and len(s["methods"]["replayed_family"]["found"]) >= len(s["methods"]["cited_family"]["found"])
    out += ["", f"The rule set before the second world ran asked whether replaying the family would again spare at least one correct decision that citations flagged, while finding as many wrong ones. **It {'did' if ok else 'did not'}.**", "",
            "**Extra model calls** (first world, second world): "
            f"citations 0, 0; asking {f['cost']['asked']}, {s['cost']['asked']}; replaying the family {f['cost']['replayed_family']}, {s['cost']['replayed_family']}. "
            f"Using citations as a shortlist and replaying only those gives {len(f['cite_then_replay']['found']) + len(s['cite_then_replay']['found'])} of {wrong} found and {len(f['cite_then_replay']['needless']) + len(s['cite_then_replay']['needless'])} needless for {f['cost']['cite_then_replay']}, {s['cost']['cite_then_replay']} calls. That combination was worked out after the results were known.", "",
            "## 4. A world where the memories were never written (first world)", "",
            f"The same {n['of']} alerts, with the three ended memories left out from the start. {len(n['changed_after_ending'])} decisions made after an ending come out differently: {', '.join(n['changed_after_ending'])}. "
            + ("This is exactly the list that replaying the family gave." if sorted(n["changed_after_ending"]) == sorted(f["methods"]["replayed_family"]["picked"]) else f"Replaying the family gave {', '.join(f['methods']['replayed_family']['picked'])}.")
            + f" (Another {len(n['changed']) - len(n['changed_after_ending'])} differ from before the endings, when closing was right.)", "",
            "## 5. After the recall (first world)", "",
            f"{R['repair']['withdrawn']} notes were withdrawn from Meko and {R['repair']['corrections']} corrections stored. Looked up afresh, {R['repair']['not_closed']} of {R['repair']['asked']} recalled alerts were no longer closed, and withdrawn notes came back in {R['repair']['withdrawn_seen_again']} look-ups. These are proposals; the recorded decisions are not changed.", "",
            "## 6. The desk itself", "", "| | First world | Second world |", "|---|---|---|",
            f"| Alerts | {f['alerts']} | {s['alerts']} |", f"| Verdicts that agree with the answer key (close or not) | {f['right']} | {s['right']} |",
            f"| Closed decisions that saw an ended memory or a copy | {len(f['exposed'])} | {len(s['exposed'])} |",
            f"| Notes written by the shift lead | {f['lineage']['notes']} | {s['lineage']['notes']} |",
            f"| of those, traced to an ended memory | {f['lineage']['traced']} | {s['lineage']['traced']} |",
            f"| Notes that name an ended subject but were not traced to it | {sum(map(len, f['lineage']['untraced'].values()))} | {sum(map(len, s['lineage']['untraced'].values()))} |",
            f"| Frozen contexts checked against their hash | {f['contexts_checked']} | {s['contexts_checked']} |", ""]
    return "\n".join(out)
