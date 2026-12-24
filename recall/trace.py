"""Read a run back out of Meko. The audit, the notice and the page start here, not from local files.

desk datapack    one conversation per alert (triage turn, closer turn), one per handover, one for the opening memory
audit datapack   the frozen contexts (artifacts), one conversation per audited decision, one per recall

Two accounts of every look-up are compared: what the desk wrote down, and what Meko's own log says it returned.
The log names ordinary notes by ID. Collective notes and reference pages it only counts, so for those only the number is compared.
"""
import json

from . import ledger
from .desk import pack, render
from .model import key_of


class NoRun(RuntimeError):
    pass


def find(meko, tag):
    have = meko.datapacks()
    if pack(tag, "desk") not in have or pack(tag, "audit") not in have:
        raise NoRun(f"This Meko holds no run called {tag!r}. `python3 -m recall restore {tag}` puts the recorded one back without any model call.")
    return have[pack(tag, "desk")], have[pack(tag, "audit")]


def read_run(meko, tag):
    desk, audit = find(meko, tag)
    vault = next(i for i, t in meko.conversations(audit, "auditor") if t == "Frozen contexts")
    memories, decisions = {}, []
    for agent in ("setup", "lead"):
        for conv, _ in meko.conversations(desk, agent):
            for t in meko.turns(desk, conv, agent):
                m = t["metadata"]
                for row in m.get("memories", []) + ([m["memory"]] if "memory" in m else []):
                    memories.setdefault(row["id"], dict(row, collective=m.get("collective", False)))
    for conv, _ in meko.conversations(desk, "desk"):
        turns = {t["metadata"].get("kind"): t for t in meko.turns(desk, conv, "desk")}
        if "verdict" not in turns:
            continue
        a, b = turns["triage"], turns["verdict"]
        am, bm = a["metadata"], b["metadata"]
        logged = meko.searches(desk, conv)[0]
        own = [i for i in am["meko_ids"] if i not in {memories[c]["meko_id"] for c in am["collective"]}]
        agrees = logged["memories"][:len(own)] == own and logged["pages_and_collective"] == am["found"]["collective"] + am["found"]["pages"]
        decisions.append(dict(alert=am["alert"], title=am["title"], asked=a["input"], shift=am["shift"], verdict=b["output"], reason=b["reasoning"], plan=b["plan"], retrieved=am["shown"], collective=am["collective"],
                              relied_on=bm["relied_on"], bundle=bm["frozen_context"], key=bm["question"], call=bm["call"], model=bm["model"],
                              tokens_in=bm["tokens_in"], tokens_out=bm["tokens_out"], conversation=conv, meko_log=dict(logged, agrees=agrees, restored=am.get("restored", False), same_today=am.get("same_today"))))
    decisions.sort(key=lambda d: d["alert"])
    return dict(tag=tag, memory_store=f"{meko.kind} {meko.version()}", datapacks=dict(desk=desk, audit=audit, vault=vault), memories=list(memories.values()), decisions=decisions)


def read_audit(meko, run):
    """The recall requests, the replays and the later look-ups, from the audit datapack."""
    dp, out = run["datapacks"]["audit"], dict(tag=run["tag"], requests={}, replays=[], only_family=[], again=[], asked=[], steps=[])
    for conv, _ in meko.conversations(dp, "auditor"):
        for t in meko.turns(dp, conv, "auditor"):
            m = t["metadata"]
            if m.get("kind") == "request":
                out["requests"][m["key"]] = {k: m[k] for k in ("name", "memory", "ends_after", "ended", "by")}
            elif m.get("kind") == "replay":
                out[dict(after_recall="again", only_family="only_family").get(m["condition"], "replays")].append(dict(
                    alert=m["alert"], condition=m["condition"], removed=m["removed"], sample=m["sample"], verdict=t["output"], reason=t["reasoning"], relied_on=m["relied_on"],
                    key=m["question"], call=m["call"], **({"retrieved": m["shown"], "collective": m["collective"], "looked_up_in": m["looked_up_in"], "question": t["input"]} if "shown" in m else {})))
            elif m.get("kind") == "asked":
                out["asked"].append(dict(alert=m["alert"], depends_on=m["depends_on"], explanation=t["reasoning"], call=m["call"]))
            elif m.get("kind") == "step":
                out["steps"].append(dict(step=m["step"], what=t["output"], **m["data"]))
    out["scope"] = scope(run, out["requests"])
    return out


def scope(run, requests):
    """For each memory a person says has ended: its family, and the closed decisions that saw any of it."""
    db, out = ledger.build(run), {}
    for key, r in requests.items():
        out[key] = dict(memory=r["memory"], ends_after=r["ends_after"], family=ledger.family(db, r["memory"]), exposed=ledger.exposed(db, r["memory"], r["ends_after"]))
    db.close()
    return out


def thaw(meko, run, decision, closer):
    """The frozen context, by its hash. Proves the replay starts from the text the closer read."""
    p = run["datapacks"]
    bundle = json.loads(meko.get(p["audit"], p["vault"], "auditor", decision["bundle"]))
    if key_of(closer, render(bundle)) != decision["key"]:
        raise RuntimeError(f"{decision['alert']}: the frozen context does not give back the recorded question")
    return bundle


def without(audit, alert, removed):
    """The answers of one decision with exactly these notes taken out."""
    got = [r for r in audit["replays"] if r["alert"] == alert and set(r["removed"]) == set(removed)]
    return [r for r in got if r["condition"] == "without_family"] or got


def flips(samples):
    """The majority of the samples would not have closed the alert."""
    return sum(s["verdict"] != "close" for s in samples) * 2 > len(samples)


def recall_list(run, audit):
    """{request: [decisions to reopen]}: closed after the memory ended, and not closed without its family."""
    shown = {d["alert"]: d["retrieved"] for d in run["decisions"]}
    return {k: [a for a in s["exposed"] if flips(without(audit, a, set(shown[a]) & set(s["family"])))] for k, s in audit["scope"].items()}
