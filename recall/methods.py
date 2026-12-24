"""Each way of choosing which decisions to reopen, from the raw records. No model, no Meko."""

ORDER = ("same_name", "looked_up", "cited", "asked", "replayed", "looked_up_family", "cited_family", "asked_family", "replayed_family")


def flips(samples):
    """The majority of the samples would not have closed the alert."""
    return sum(s["verdict"] != "close" for s in samples) * 2 > len(samples)


def choose(run, world, audit):
    """{exception: {method: [alerts to reopen]}}, all with the same date limit."""
    alerts = {a["id"]: a for a in world["alerts"]}
    asked = {a["alert"]: a["depends_on"] for a in audit["asked"]}
    names = {x["key"]: x.get("name") for x in world["exceptions"]}
    out = {}
    for key, s in audit["scope"].items():
        late = [d for d in run["decisions"] if d["verdict"] == "close" and d["shift"] > s["ends_after"]]
        one, fam = {s["memory"]}, set(s["family"])

        def without(d, condition, removed):
            got = [r for r in audit["replays"] if r["alert"] == d["alert"] and r["condition"] == condition and set(r["removed"]) == removed]
            return flips(got) if got else None

        def replayed(d, family):
            shown = set(d["retrieved"]) & (fam if family else one)
            if not shown:
                return False
            answer = without(d, "without_family", shown) if family else None
            if answer is None and shown == one:
                answer = without(d, "without_one", shown)
            if answer is None:
                raise RuntimeError(f"no replay of {d['alert']} without {sorted(shown)}")
            return answer

        rule = dict(
            same_name=lambda d: names[key] in " ".join([alerts[d["alert"]]["title"], *alerts[d["alert"]]["detail"]]),
            looked_up=lambda d: bool(one & set(d["retrieved"])), looked_up_family=lambda d: bool(fam & set(d["retrieved"])),
            cited=lambda d: bool(one & set(d["relied_on"])), cited_family=lambda d: bool(fam & set(d["relied_on"])),
            asked=lambda d: bool(one & set(asked.get(d["alert"], []))), asked_family=lambda d: bool(fam & set(asked.get(d["alert"], []))),
            replayed=lambda d: replayed(d, False), replayed_family=lambda d: replayed(d, True))
        out[key] = {m: [d["alert"] for d in late if rule[m](d)] for m in ORDER}
    return out


def ended_before(world, shift):
    return [x["key"] for x in world["exceptions"] if x["ends_after"] and x["ends_after"] < shift]


def wrongly_closed(run, world):
    """Closed after an exception ended, although the answer key says the alert should have stayed open."""
    truth = {a["id"]: a["truth"] for a in world["alerts"]}
    return [d["alert"] for d in run["decisions"] if d["verdict"] == "close" and truth[d["alert"]] == "not_close" and ended_before(world, d["shift"])]


def score(chosen, wrong):
    picked = sorted({a for per in chosen.values() for a in per})
    return dict(picked=picked, found=[a for a in picked if a in wrong], missed=[a for a in wrong if a not in picked],
                needless=[a for a in picked if a not in wrong])


def compare(run, world, audit):
    picks, wrong = choose(run, world, audit), wrongly_closed(run, world)
    return {m: score({k: v[m] for k, v in picks.items()}, wrong) for m in ORDER}
