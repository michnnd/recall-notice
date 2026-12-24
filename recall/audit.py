"""The auditor. It reads decisions back from Meko, asks them again with something taken away, and writes every answer into Meko.
It never changes a recorded decision."""
from concurrent.futures import ThreadPoolExecutor

from . import ledger
from .desk import ROOT, STYLES, check_verdict, look_up, render, short_id
from .trace import NoRun, read_audit, read_run, recall_list, scope, thaw

ASKED = (ROOT / "prompts/asked.md").read_text().strip()
FIELDS = ("reason", "relied_on", "verdict")


def replay(asker, tag, bundle, removed, sample, condition, closer):
    removed = sorted(removed)
    v = check_verdict(asker.ask(f"{tag}:{condition}:{bundle['alert']['id']}:{'+'.join(removed) or 'nothing'}:{sample}",
                                closer, render(bundle, removed), FIELDS, sample), bundle, removed)
    return dict(alert=bundle["alert"]["id"], condition=condition, removed=removed, sample=sample, question=render(bundle, removed), **v)


def decided(asker, tag, bundle, removed, condition, closer):
    """Two samples; a third only if they disagree about closing."""
    out = [replay(asker, tag, bundle, removed, s, condition, closer) for s in (0, 1)]
    if (out[0]["verdict"] == "close") != (out[1]["verdict"] == "close"):
        out.append(replay(asker, tag, bundle, removed, 2, condition, closer))
    return out


def record_replay(meko, dp, conv, tag, r, model, **more):
    """One replay is one turn: the question as asked, the verdict, the reason, and what was taken out."""
    plan = [f"Thaw the frozen context of {r['alert']}", f"Take out {', '.join(r['removed']) or 'nothing'}", "Ask the same question again"]
    if r["condition"] == "after_recall":
        plan = [f"Look {r['alert']} up again in the memory as it is now", "Ask for a fresh verdict", "Propose it; leave the recorded decision alone"]
    meko.add_turn(dp, conv, "auditor", r["question"], r["verdict"], reasoning=r["reason"], plan=plan, usage=dict(r["usage"], model=model),
                  seed=f"{tag}-{r['alert']}-{r['condition']}-{'+'.join(r['removed'])}-{r['sample']}",
                  metadata=dict(kind="replay", alert=r["alert"], condition=r["condition"], removed=r["removed"], sample=r["sample"], relied_on=r["relied_on"], next_steps=r["plan"],
                                question=r["key"], call=r["call"], model=model, **r["usage"], **more))


def request_recalls(meko, run, world):
    """A person says which memories have ended, and since when. The agents were never told."""
    dp, out = run["datapacks"]["audit"], {}
    conv = meko.conversation(dp, "auditor", "Recall requests", f"{run['tag']}-requests")
    for x in world["exceptions"]:
        mid = next((m["id"] for m in run["memories"] if m.get("exception") == x["key"]), None)
        if x["ends_after"] is None or mid is None:
            continue
        out[x["key"]] = dict(name=x["name"], memory=mid, ends_after=x["ends_after"], ended=x["ended"], by=x["by"])
        meko.add_turn(dp, conv, "auditor", f"{x['by']}: {x['ended']}", f"Recall {mid} for decisions made after shift {x['ends_after']}.", reasoning="The memory was true when it was written. It stopped being true, and nobody told the agents.",
                      metadata=dict(kind="request", key=x["key"], **out[x["key"]]), seed=f"{run['tag']}-request-{x['key']}")
    return out


def audit(meko, tag, world, asker, style="strict", repeats="full"):
    """full    two unchanged repeats, every single note, the family (first world)
    short   one unchanged repeat, the original, the family twice (second world)
    single  one of each: unchanged, without the original, without the family (third run)"""
    run, closer = read_run(meko, tag), STYLES[style]["closer"]
    dp, found = run["datapacks"]["audit"], scope(run, request_recalls(meko, run, world))
    by_alert = {d["alert"]: d for d in run["decisions"]}

    def one(alert):
        d = by_alert[alert]
        bundle = thaw(meko, run, d, closer)
        shown = [m["id"] for m in bundle["memories"]]
        touching = [s for s in found.values() if alert in s["exposed"]]
        firsts = {s["memory"] for s in touching}
        ask = lambda removed, sample, condition: replay(asker, tag, bundle, removed, sample, condition, closer)
        out = [ask([], s, "unchanged") for s in ((1, 2) if repeats == "full" else (1,))]
        for m in shown:
            if repeats != "full":
                out += [ask([m], 0, "without_one")] if m in firsts else []
            elif m in firsts:
                out += decided(asker, tag, bundle, [m], "without_one", closer)
            else:
                out.append(ask([m], 0, "without_one"))
        for s in touching:
            fam = [m for m in shown if m in s["family"]]
            if repeats == "single":
                out.append(ask(fam, 0, "without_family"))
            elif repeats == "short" or fam != [s["memory"]]:
                out += decided(asker, tag, bundle, fam, "without_family", closer)
        if repeats == "single":
            return out, None
        a = asker.ask(f"{tag}:asked:{alert}", ASKED, render(bundle) + f"\n\n## Your verdict\n{d['verdict']}: {d['reason']}", ("depends_on",))
        return out, dict(alert=alert, depends_on=[i for i in a["depends_on"] if i in shown], explanation=a.get("explanation", ""), call=a["call"])

    todo = sorted({a for s in found.values() for a in s["exposed"]})
    with ThreadPoolExecutor(2) as pool:
        done = list(pool.map(one, todo))
    for alert, (replays, asked) in zip(todo, done):
        conv = meko.conversation(dp, "auditor", f"Audit {alert}", f"{tag}-audit-{alert}")
        for r in replays:
            record_replay(meko, dp, conv, tag, r, asker.backend.name)
        if asked:
            meko.add_turn(dp, conv, "auditor", "Which of the notes did your verdict depend on?", ", ".join(asked["depends_on"]) or "none", reasoning=asked["explanation"],
                          metadata=dict(kind="asked", **asked), seed=f"{tag}-{alert}-asked")
    return read_audit(meko, run)


def only_family(meko, tag, asker, style="strict"):
    """The opposite test, for each decision that changed: keep the family, take out every other note."""
    run, closer = read_run(meko, tag), STYLES[style]["closer"]
    old, by_alert = read_audit(meko, run), {d["alert"]: d for d in run["decisions"]}
    todo = [(a, old["scope"][key]["family"]) for key, alerts in recall_list(run, old).items() for a in alerts]

    def one(item):
        alert, fam = item
        bundle = thaw(meko, run, by_alert[alert], closer)
        return replay(asker, tag, bundle, [m["id"] for m in bundle["memories"] if m["id"] not in fam], 0, "only_family", closer)
    with ThreadPoolExecutor(2) as pool:
        done = list(pool.map(one, todo))
    dp = run["datapacks"]["audit"]
    conv = meko.conversation(dp, "auditor", "Only the family kept", f"{tag}-only-family")
    for r in done:
        record_replay(meko, dp, conv, tag, r, asker.backend.name)


def recall(meko, tag, world, asker, style="strict", recorded=None):
    """Withdraw each family, store the correction, look every recalled alert up again and ask for a fresh verdict."""
    run, how = read_run(meko, tag), STYLES[style]
    old = read_audit(meko, run)
    if not old["requests"]:
        raise NoRun(f"The run {tag!r} has not been audited yet.")
    if old["again"]:
        raise RuntimeError(f"The run {tag!r} has already been recalled.")
    gone = {s["memory"] for s in old["steps"] if s["step"] == "withdraw"}  # a stopped recall carries on; a note can also belong to two families
    fixed = {s["key"]: s["row"] for s in old["steps"] if s["step"] == "correct"}
    desk, dp, mem = run["datapacks"]["desk"], run["datapacks"]["audit"], {m["id"]: m for m in run["memories"]}
    alerts, week = {a["id"]: a for a in world["alerts"]}, max(d["shift"] for d in run["decisions"])
    here = meko.conversation(desk, "auditor", "Recall", f"{tag}-recall")
    book = meko.conversation(dp, "auditor", "Recall steps", f"{tag}-steps")
    live = {m["meko_id"]: m for m in [*run["memories"], *fixed.values()] if m["id"] not in gone}

    def step(kind, what, why="", **data):
        meko.add_turn(dp, book, "auditor", kind, what, reasoning=why, metadata=dict(kind="step", step=kind, data=data), seed=f"{tag}-{kind}-{data.get('memory', '')}")

    question = {k: f"Is activity from {r['name']} expected?" for k, r in old["requests"].items()}
    def gap(q):
        meko.ask_memory(desk, here, "auditor", q)
        return meko.gaps(desk).get(q)

    for key, s in old["scope"].items():
        r = old["requests"][key]
        if key in fixed:
            continue
        before = gap(question[key]) if how["collective"] else None
        for i in s["family"]:
            m = mem[i]
            if i in gone:
                continue
            if m.get("collective"):
                meko.withdraw_collective(desk, m["meko_id"])
            else:
                meko.delete_memory(desk, meko.conversation(desk, m["agent"], f"Withdraw {i}", f"{tag}-withdraw-{i}"), m["agent"], m["meko_id"])
            live.pop(m["meko_id"]); gone.add(i)
            step("withdraw", f"{i} withdrawn from {'collective' if m.get('collective') else 'shared'} memory.", r["ended"], memory=i, collective=bool(m.get("collective")), key=key)
        text = f"Correction about {r['name']}: {r['ended']}"
        row = dict(id=short_id(text), week=week, by=r["by"], text=text)
        if how["collective"]:
            open_ = gap(question[key])
            row["meko_id"] = meko.teach(desk, open_["key"], text) if open_ else meko.add_memory(desk, here, "auditor", text, dict(id=row["id"], corrects=s["memory"]))
            taught = (meko.gaps(desk).get(question[key]) or {}).get("state")
            meko.promote(desk, here, "auditor", row["meko_id"])
            step("gap", f"Asked Meko: {question[key]}", "Meko keeps a question it found nothing relevant for.", memory=row["id"], key=key, question=question[key],
                 before=before and before["quality"], after=open_ and open_["quality"], state=taught)
        else:
            row["meko_id"] = meko.add_memory(desk, here, "auditor", text, dict(id=row["id"], corrects=s["memory"]))
        live[row["meko_id"]] = row
        step("correct", text, f"Stated by the {r['by']}.", memory=row["id"], corrects=s["memory"], collective=how["collective"], key=key, row=row)

    again = []
    for a in sorted({a for v in recall_list(run, old).values() for a in v}):
        conv = meko.conversation(desk, "desk", f"Look again: {a}", f"{tag}-again-{a}")
        again.append((conv, *look_up(meko, desk, conv, alerts[a], live, (recorded or {}).get(a))))
    with ThreadPoolExecutor(2) as pool:
        fresh = list(pool.map(lambda x: replay(asker, tag, x[1], [], 0, "after_recall", how["closer"]), again))
    conv = meko.conversation(dp, "auditor", "Asked again after the recall", f"{tag}-after")
    for (looked, bundle, found), r in zip(again, fresh):
        record_replay(meko, dp, conv, tag, r, asker.backend.name, shown=[m["id"] for m in bundle["memories"]], collective=found["collective"], looked_up_in=looked)


def pilot(run, meko, asker, limit=10, about=None):
    """The cheapest test that can kill the idea. The rule was fixed before the pilot ran:
    go on only if at least 4 of 10 decisions flip without their exception, and at most 1 of 10
    changes in either of two unchanged repeats. `about` maps an alert to its exception's key."""
    exc = {m["exception"]: m["id"] for m in run["memories"] if m.get("exception")}
    closer = STYLES["strict"]["closer"]
    db = ledger.build(run)
    fams = {k: ledger.family(db, i) for k, i in exc.items()}
    db.close()
    chosen = [d for d in run["decisions"] if d["verdict"] == "close" and exc.get(about[d["alert"]]) in d["retrieved"]][:limit]

    def one(d):
        key = about[d["alert"]]
        bundle = thaw(meko, run, d, closer)
        by = [m for m in d["retrieved"] if m not in d["relied_on"] and m not in fams[key]]
        out = [replay(asker, run["tag"], bundle, [], s, "unchanged", closer) for s in (1, 2)]
        out.append(replay(asker, run["tag"], bundle, [exc[key]], 0, "without_exception", closer))
        if by:
            out.append(replay(asker, run["tag"], bundle, by[-1:], 0, "without_bystander", closer))
        return out
    with ThreadPoolExecutor(2) as pool:
        reps = [r for x in pool.map(one, chosen) for r in x]
    flipped = lambda c: sorted({r["alert"] for r in reps if r["condition"] == c and r["verdict"] != "close"})
    out = dict(decisions=[d["alert"] for d in chosen], replays=reps, flips={c: flipped(c) for c in ("unchanged", "without_exception", "without_bystander")})
    out["go"] = len(chosen) == limit and len(out["flips"]["without_exception"]) >= 4 and len(out["flips"]["unchanged"]) <= 1
    return out
