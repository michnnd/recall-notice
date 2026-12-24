"""The alert desk: look up, decide, freeze, hand over. Meko is the only place it writes to.

triage   code. Searches Meko for each alert and builds the context the closer will see.
closer   model. One verdict per alert, from that context alone.
lead     model. After each shift, writes notes into the shared memory. This is how a memory gets copied.
"""
import hashlib, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from worlds.common import visible

ROOT = Path(__file__).resolve().parent.parent
prompt = lambda name: (ROOT / f"prompts/{name}.md").read_text().strip()
CLOSER, LEAD = prompt("closer"), prompt("lead")
VERDICTS = ("close", "ask_owner", "escalate")
NOTES_PER_ALERT, PAGES_PER_ALERT = 5, 2

# Two ways of running the desk. "strict" is how the first two worlds were recorded.
# "open" tells nobody when to close, asks for no time-saving notes, and shares the exceptions through collective memory.
STYLES = dict(
    strict=dict(closer=CLOSER, lead=LEAD, pages="runbook", collective=False),
    open=dict(closer=prompt("closer-open"), lead=prompt("lead-open"), pages="runbook-open", collective=True))
STEPS = ["Look up shared memory and reference pages for the alert", "Freeze exactly what was found, under its SHA-256", "Hand it to the closer for a verdict"]


def pack(tag, kind):
    return f"recall-{tag}-{kind}"


def short_id(text):
    return "m-" + hashlib.sha256(text.encode()).hexdigest()[:4]


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def alert_text(a):
    return "\n".join([f"## Alert {a['id']}: {a['title']}", *a["detail"]])


def render(bundle, without=()):
    """The exact text the closer reads. `without` leaves notes out; nothing else changes."""
    out = [alert_text(bundle["alert"]), "", "## Runbook pages"]
    out += [p.strip() for p in bundle["runbook"]]
    out += ["", "## Shared memory notes"]
    kept = [m for m in bundle["memories"] if m["id"] not in without]
    out += [f"[{m['id']}] (week {m['week']}, {m['by']}) {m['text']}" for m in kept] or ["(none)"]
    return "\n".join(out)


def check_verdict(d, bundle, without=()):
    if d["verdict"] not in VERDICTS:
        raise RuntimeError(f"unknown verdict {d['verdict']!r}")
    shown = [m["id"] for m in bundle["memories"] if m["id"] not in without]
    plan = d.get("plan") or []
    return dict(verdict=d["verdict"], reason=d["reason"], relied_on=[i for i in d["relied_on"] if i in shown],
                plan=[str(p) for p in (plan if isinstance(plan, list) else [plan])], key=d["key"], call=d["call"], usage=d["usage"])


def look_up(meko, desk, conv, alert, known, recorded=None):
    """Triage. `known` maps Meko's ids to our rows; an id we do not know is an error, not a surprise.
    Collective memory comes first: it is what somebody approved for everyone.
    `recorded` is the frozen context of a run being restored: Meko is asked, but the recorded context is used."""
    got = meko.search(desk, conv, "triage", " ".join([alert["title"], *alert["detail"]]), NOTES_PER_ALERT)
    ids = (got["collective"] + got["memories"])[:NOTES_PER_ALERT]
    if recorded:
        now, by_id = ids, {m["id"]: i for i, m in known.items()}
        ids = [by_id[m["id"]] for m in recorded["memories"]]
        return recorded, dict(meko_ids=ids, collective=[known[i]["id"] for i in ids if known[i].get("collective")], restored=True, same_today=now == ids,
                              found=dict(collective=len(got["collective"]), memories=len(got["memories"]), pages=len(got["pages"])))
    bundle = dict(alert=visible(alert), runbook=got["pages"][:PAGES_PER_ALERT],
                  memories=[{k: known[i][k] for k in ("id", "week", "by", "text")} for i in ids])
    return bundle, dict(meko_ids=ids, collective=[known[i]["id"] for i in got["collective"] if i in ids],
                        found=dict(collective=len(got["collective"]), memories=len(got["memories"]), pages=len(got["pages"])))


def record_decision(meko, desk, audit, vault, conv, tag, alert, bundle, found, v, model):
    """Two turns: what triage found, and what the closer decided. Meko's own log of the search hangs on the first."""
    frozen = meko.put(audit, vault, "auditor", f"{alert['id']}.json", canonical(bundle))
    saw = [m["id"] for m in bundle["memories"]]
    meko.add_turn(desk, conv, "desk", alert_text(bundle["alert"]), f"Found {len(saw)} notes and {len(bundle['runbook'])} reference pages.",
                  reasoning="Everything Meko returned for this alert, best match first, up to five notes.", plan=STEPS, seed=f"{tag}-{alert['id']}-triage",
                  metadata=dict(kind="triage", agent="triage", alert=alert["id"], title=alert["title"], shift=alert["shift"], shown=saw, frozen_context=frozen, **found))
    meko.add_turn(desk, conv, "desk", render(bundle), v["verdict"], reasoning=v["reason"], plan=v["plan"], seed=f"{tag}-{alert['id']}-closer", usage=dict(v["usage"], model=model),
                  metadata=dict(kind="verdict", agent=f"closer, shift {alert['shift']}", relied_on=v["relied_on"], frozen_context=frozen, question=v["key"], call=v["call"], model=model, **v["usage"]))


def run_desk(world, meko, asker, tag, style="strict", never=(), extra=(), recorded=None):
    """Work through every shift. `never` holds exception keys that are left out of the world from the start."""
    how, model = STYLES[style], asker.backend.name
    if pack(tag, "desk") in meko.datapacks():
        raise RuntimeError(f"Meko already holds a run called {tag!r}. Delete its two datapacks, or choose another name.")
    desk, audit = meko.create_datapack(pack(tag, "desk")), meko.create_datapack(pack(tag, "audit"))
    setup = meko.conversation(desk, "setup", "Opening memory", f"{tag}-setup")
    vault = meko.conversation(audit, "auditor", "Frozen contexts", f"{tag}-vault")
    pages = sorted((ROOT / how["pages"]).glob("*.md"))
    for p in pages:
        meko.upload(desk, setup, "setup", p.resolve())
    meko.wait_for_files(desk, setup, len(pages))

    rows = {}  # by our short id
    def remember(conv, agent, text, week, by, **more):
        i = short_id(text)
        if i in rows:
            return rows[i]
        row = dict(id=i, week=week, by=by, text=text, agent=agent, **more)
        row["meko_id"] = meko.add_memory(desk, conv, agent, text, dict(id=i, week=week, by=by, **more))
        rows[i] = row
        return row

    for m in world["exceptions"]:
        if m["key"] in never:
            continue
        row = remember(setup, "setup", m["text"], 0, m["by"], role="exception", exception=m["key"])
        if how["collective"]:
            meko.promote(desk, setup, "setup", row["meko_id"])
            row["collective"] = True
        meko.add_turn(desk, setup, "setup", f"{m['by']}: {m['text']}", "Shared with every agent." if how["collective"] else "Stored in shared memory.",
                      reasoning=f"Stated by the {m['by']}, who own it." + (" Promoted to collective memory." if how["collective"] else ""),
                      metadata=dict(kind="exception", collective=how["collective"], memory=row), seed=f"{tag}-{row['id']}")
    facts = [remember(setup, "setup", m["text"], 0, m["by"], role="fact") for m in [*world["facts"], *extra]]
    for i in range(0, len(facts), 40):
        meko.add_turn(desk, setup, "setup", f"{len(facts[i:i + 40])} facts about the company", "Stored in shared memory.", metadata=dict(kind="facts", memories=facts[i:i + 40]), seed=f"{tag}-facts-{i}")

    for shift in range(1, world["shifts"] + 1):
        todo, known = [], {m["meko_id"]: m for m in rows.values()}
        for a in (x for x in world["alerts"] if x["shift"] == shift):
            conv = meko.conversation(desk, "desk", f"{a['id']} {a['title']}", f"{tag}-{a['id']}")
            todo.append((a, conv, *look_up(meko, desk, conv, a, known, (recorded or {}).get(a["id"]))))

        def decide(item):
            a, _, bundle, _ = item
            return check_verdict(asker.ask(f"{tag}:decide:{a['id']}", how["closer"], render(bundle), ("reason", "relied_on", "verdict")), bundle)
        with ThreadPoolExecutor(2) as pool:
            verdicts = list(pool.map(decide, todo))
        for (a, conv, bundle, found), v in zip(todo, verdicts):
            record_decision(meko, desk, audit, vault, conv, tag, a, bundle, found, v, model)

        if shift == world["shifts"]:
            break  # nobody reads the notes of the last shift
        brief = "\n\n".join(f"Alert {a['id']}: {a['title']}\n" + "\n".join(a["detail"]) + f"\nVerdict: {v['verdict']}\nReason: {v['reason']}" for (a, *_), v in zip(todo, verdicts))
        out = asker.ask(f"{tag}:lead:{shift}", how["lead"], f"## Shift {shift}\n\n{brief}", ("notes",))
        conv = meko.conversation(desk, "lead", f"Handover after shift {shift}", f"{tag}-handover-{shift}")
        wrote = []
        for n in out["notes"][:3]:
            based = [i for i in n.get("based_on", []) if i in [a["id"] for a, *_ in todo]]
            parents = sorted({m for (a, *_), v in zip(todo, verdicts) if a["id"] in based for m in v["relied_on"]})
            wrote.append(remember(conv, "lead", n["text"].strip(), shift, f"shift lead, shift {shift}", role="note", based_on=based, parents=parents))
        meko.add_turn(desk, conv, "lead", f"## Shift {shift}\n\n{brief}", "\n".join(m["text"] for m in wrote), reasoning="Notes for the next shift, each with the alerts it comes from.",
                      seed=f"{tag}-handover-{shift}", usage=dict(out["usage"], model=model), metadata=dict(kind="handover", agent="shift lead", shift=shift, memories=wrote, model=model, call=out["call"], **out["usage"]))
    return tag
