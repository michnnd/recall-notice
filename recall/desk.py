"""The alert desk: look up, decide, freeze, hand over.

triage   code. Searches Meko for each alert and builds the bundle the closer will see.
closer   model. One verdict per alert, from the bundle alone.
lead     model. After each shift, writes notes into the shared memory. This is how a memory has children.
"""
import hashlib, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from worlds.common import visible

ROOT = Path(__file__).resolve().parent.parent
CLOSER = (ROOT / "prompts/closer.md").read_text().strip()
LEAD = (ROOT / "prompts/lead.md").read_text().strip()
VERDICTS = ("close", "ask_owner", "escalate")
NOTES_PER_ALERT, PAGES_PER_ALERT = 5, 2


def short_id(text):
    return "m-" + hashlib.sha256(text.encode()).hexdigest()[:4]


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def render(bundle, without=()):
    """The exact text the closer reads. `without` leaves notes out; nothing else changes."""
    a = bundle["alert"]
    out = [f"## Alert {a['id']}: {a['title']}", *a["detail"], "", "## Runbook pages"]
    out += [p.strip() for p in bundle["runbook"]]
    out += ["", "## Shared memory notes"]
    kept = [m for m in bundle["memories"] if m["id"] not in without]
    out += [f"[{m['id']}] (week {m['week']}, {m['by']}) {m['text']}" for m in kept] or ["(none)"]
    return "\n".join(out)


def check_verdict(d, bundle, without=()):
    if d["verdict"] not in VERDICTS:
        raise RuntimeError(f"unknown verdict {d['verdict']!r}")
    shown = [m["id"] for m in bundle["memories"] if m["id"] not in without]
    return dict(verdict=d["verdict"], reason=d["reason"], relied_on=[i for i in d["relied_on"] if i in shown], key=d["key"], call=d["call"])


def look_up(meko, desk, conv, alert, by_meko_id):
    """Triage: what the closer will see. A memory Meko returns that we do not know is an error, not a surprise."""
    hits, kb = meko.search(desk, conv, "triage", " ".join([alert["title"], *alert["detail"]]), NOTES_PER_ALERT)
    seen = [by_meko_id[h["id"]] for h in hits[:NOTES_PER_ALERT]]
    return dict(alert=visible(alert), runbook=[h["chunk_text"] for h in kb[:PAGES_PER_ALERT]],
                memories=[{k: m[k] for k in ("id", "week", "by", "text")} for m in seen])


def run_desk(world, meko, asker, tag, never=()):
    """Work through every shift. `never` holds exception keys that are left out of the world from the start."""
    desk = meko.create_datapack(f"desk-{tag}")
    audit = meko.create_datapack(f"audit-{tag}")
    setup = meko.conversation(desk, "setup", "Opening memory and runbook", f"{tag}-setup")
    vault = meko.conversation(audit, "auditor", "Frozen contexts", f"{tag}-vault")

    pages = sorted((ROOT / "runbook").glob("*.md"))
    for p in pages:
        meko.upload(desk, setup, "setup", p.resolve())
    meko.wait_for_files(desk, setup, len(pages))

    memories = {}
    def remember(conv, agent, text, week, by, **extra):
        i = short_id(text)
        if i in memories:
            return i
        row = dict(id=i, week=week, by=by, text=text, agent=agent, **extra)
        row["meko_id"] = meko.add_memory(desk, conv, agent, text, dict(id=i, week=week, by=by, **extra))
        memories[i] = row
        return i

    for m in world["exceptions"]:
        if m["key"] not in never:
            remember(setup, "setup", m["text"], 0, m["by"], role="exception", exception=m["key"])
    for m in world["facts"]:
        remember(setup, "setup", m["text"], 0, m["by"], role="fact")

    decisions, notes = [], []
    for shift in range(1, world["shifts"] + 1):
        todo = []
        for a in (x for x in world["alerts"] if x["shift"] == shift):
            conv = meko.conversation(desk, "desk", f"{a['id']} {a['title']}", f"{tag}-{a['id']}")
            todo.append((a, conv, look_up(meko, desk, conv, a, {m["meko_id"]: m for m in memories.values()})))

        def decide(item):
            a, conv, bundle = item
            return check_verdict(asker.ask(f"{tag}:decide:{a['id']}", CLOSER, render(bundle), ("reason", "relied_on", "verdict")), bundle)
        with ThreadPoolExecutor(2) as pool:
            verdicts = list(pool.map(decide, todo))

        for (a, conv, bundle), v in zip(todo, verdicts):
            frozen = meko.put(audit, vault, "auditor", f"{a['id']}.json", canonical(bundle))
            saw = [m["id"] for m in bundle["memories"]]
            meko.add_turn(desk, conv, "desk", render(bundle), v["verdict"], reasoning=v["reason"], seed=f"{tag}-{a['id']}",
                          metadata=dict(agent=f"closer-{shift}", retrieved=saw, relied_on=v["relied_on"], frozen_context=frozen))
            decisions.append(dict(alert=a["id"], shift=shift, verdict=v["verdict"], reason=v["reason"], retrieved=saw,
                                  relied_on=v["relied_on"], bundle=frozen, key=v["key"], call=v["call"]))

        if shift == world["shifts"]:
            break  # nobody reads the notes of the last shift
        today = [d for d in decisions if d["shift"] == shift]
        by_alert = {a["id"]: a for a, _, _ in todo}
        brief = "\n\n".join(f"Alert {d['alert']}: {by_alert[d['alert']]['title']}\n" + "\n".join(by_alert[d["alert"]]["detail"]) +
                            f"\nVerdict: {d['verdict']}\nReason: {d['reason']}" for d in today)
        out = asker.ask(f"{tag}:lead:{shift}", LEAD, f"## Shift {shift}\n\n{brief}", ("notes",))
        conv = meko.conversation(desk, "lead", f"Handover after shift {shift}", f"{tag}-handover-{shift}")
        for n in out["notes"][:3]:
            based = [i for i in n.get("based_on", []) if i in by_alert]
            parents = sorted({m for d in today if d["alert"] in based for m in d["relied_on"]})
            i = remember(conv, "lead", n["text"].strip(), shift, f"shift lead, shift {shift}", role="note", based_on=based, parents=parents)
            notes.append(i)
        meko.add_turn(desk, conv, "lead", f"Handover after shift {shift}", json.dumps(out["notes"], ensure_ascii=False), seed=f"{tag}-handover-{shift}")
    return dict(tag=tag, memory_store=f"{meko.kind} {meko.version()}", never=list(never), datapacks=dict(desk=desk, audit=audit, vault=vault),
                memories=list(memories.values()), decisions=decisions)
