"""The sentence at the top of the page, counted again from the raw records with none of the project's own code.

Run with: python3 tests/check_lead.py
It reads runs/*/run.json, runs/*/audit.json and the answers in runs/calls.jsonl. The answer key is the only thing taken from worlds/.
"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from worlds import final, second

answers = {}
for line in (ROOT / "runs/calls.jsonl").read_text().splitlines():
    r = json.loads(line)
    if r["ok"]:
        answers[r["n"]] = re.search(r'"verdict"\s*:\s*"(\w+)"', r["text"])


def count():
    wrong = saw_copy = changed_alone = changed_alone_with_copy = changed_family = 0
    for name, module in (("final", final), ("second", second)):
        world = module.build()
        run, audit = (json.loads((ROOT / f"runs/{name}/{f}.json").read_text()) for f in ("run", "audit"))
        should_stay_open = {a["id"]: a["about"] for a in world["alerts"] if a["truth"] == "not_close"}
        for x in world["exceptions"]:
            if x["ends_after"] is None:
                continue
            original = next(m["id"] for m in run["memories"] if m["text"] == x["text"])
            family = {original}
            for _ in run["memories"]:  # parents before children is not assumed, so go round until nothing is added
                family |= {m["id"] for m in run["memories"] if set(m.get("parents", [])) & family}
            for d in run["decisions"]:
                shown = set(d["retrieved"]) & family
                if d["verdict"] != "close" or d["shift"] <= x["ends_after"] or should_stay_open.get(d["alert"]) != x["key"] or not shown:
                    continue
                said = lambda gone: [answers[r["call"]][1] for r in audit["replays"] if r["alert"] == d["alert"] and set(r["removed"]) == gone]
                turned = lambda v: sum(x != "close" for x in v) * 2 > len(v)
                wrong += 1
                copies = shown - {original}
                saw_copy += bool(copies)
                alone = original in shown and turned(said({original}))
                changed_alone += alone
                changed_alone_with_copy += alone and bool(copies)
                changed_family += turned(said(shown))
    return dict(wrong=wrong, saw_copy=saw_copy, changed_alone=changed_alone, changed_alone_with_copy=changed_alone_with_copy, changed_family=changed_family)


if __name__ == "__main__":
    print(count())
