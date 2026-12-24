"""The recall notice, built from what Meko holds and nothing else."""
from .trace import flips, read_audit, read_run, recall_list, without

SAY = dict(close="Close", ask_owner="Ask the owner", escalate="Escalate")


def notice(run, audit):
    mem, dec = {m["id"]: m for m in run["memories"]}, {d["alert"]: d for d in run["decisions"]}
    again, out = {r["alert"]: r for r in audit["again"]}, []
    for key, alerts in recall_list(run, audit).items():
        r, s = audit["requests"][key], audit["scope"][key]
        rows = []
        for a in alerts:
            d = dec[a]
            fam = [m for m in d["retrieved"] if m in s["family"]]
            first = without(audit, a, fam)
            alone = without(audit, a, [s["memory"]]) if s["memory"] in fam else []
            rows.append(dict(alert=a, title=d["title"], shift=d["shift"], reason=d["reason"], conversation=d["conversation"], frozen_context=d["bundle"], saw=fam, cited=[m for m in fam if m in d["relied_on"]],
                             original_removed="not shown" if not alone else "changed" if flips(alone) else "still closed",
                             without_family=[x["verdict"] for x in first], why=first[0]["reason"], after_recall=again[a]["verdict"] if a in again else None))
        out.append(dict(key=key, memory=mem[s["memory"]]["text"], written_by=mem[s["memory"]]["by"], id=s["memory"], ends_after=r["ends_after"], ended=r["ended"],
                        copies=[dict(id=i, steps=n, text=mem[i]["text"]) for i, n in s["family"].items() if n], checked=len(s["exposed"]), reopen=rows))
    return out


def as_text(items):
    out = ["RECALL NOTICE", ""]
    for n in items:
        out += [f"Withdrawn: \"{n['memory']}\" [{n['id']}, {n['written_by']}]", f"Why: {n['ended']} (after shift {n['ends_after']})", f"Written from it since: {len(n['copies'])} notes ({', '.join(c['id'] for c in n['copies']) or 'none'})",
                f"Closed decisions that saw any of these: {n['checked']}. To reopen: {len(n['reopen'])}."]
        for r in n["reopen"]:
            out += [f"  {r['alert']}  {r['title']}", f"         closed because: {r['reason']}", f"         original removed: {r['original_removed']}; original and copies removed: {', '.join(SAY[v] for v in r['without_family'])}"
                    + (f"; asked again after the recall: {SAY[r['after_recall']]}" if r["after_recall"] else "")]
        out.append("")
    return "\n".join(out)


def explain(run, audit, alert):
    """One decision in plain words, from its trace: asked, found, concluded, carried by what."""
    mem = {m["id"]: m for m in run["memories"]}
    d = next((x for x in run["decisions"] if x["alert"] == alert), None)
    if not d:
        return f"No decision {alert} in this run."
    log = d["meko_log"]
    out = [f"{alert}  {d['title']}", f"Meko conversation {d['conversation']}", "",
                               "1. ASKED", *("   " + x for x in d["asked"].splitlines()[1:]), "",
                               f"2. CAME BACK   Meko call {log['call']}, context_search by {log['agent']}: {log['pages_and_collective']} from the knowledge base, {len(log['memories'])} memories"]
    out += [f"   [{i}]{' cited' if i in d['relied_on'] else '      '}  {mem[i]['text']}  ({mem[i]['by']}{', collective memory' if i in d['collective'] else ''})" for i in d["retrieved"]]
    out += ["", "3. CONCLUDED", f"   {SAY[d['verdict']]}: {d['reason']}", *(f"   next: {p}" for p in d["plan"]), f"   {d['model']}, {d['tokens_in']} tokens in, {d['tokens_out']} out, call {d['call']}", "", "4. WHAT CARRIED IT"]
    reps = [r for r in audit["replays"] if r["alert"] == alert]
    for r in reps:
        gone = r["removed"]
        family = next((s for s in audit["scope"].values() if set(gone) and set(gone) <= set(s["family"])), None)
        what = f"without {', '.join(gone) or 'nothing'}"
        if family and gone == [family["memory"]]:
            what += " (the original)"
        elif family and r["condition"] == "without_family":
            what += " (the original and its copies)" if family["memory"] in gone else " (copies)"
        out.append(f"   {what}: {SAY[r['verdict']]}")
    return "\n".join(out + ([] if reps else ["   not replayed"]))


def from_meko(meko, tag):
    run = read_run(meko, tag)
    audit = read_audit(meko, run)
    return run, audit, notice(run, audit)
