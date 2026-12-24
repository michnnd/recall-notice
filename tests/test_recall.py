"""Run with: python3 -m unittest discover -s tests   (no model, no server, no network)"""
import contextlib, io, json, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from recall import ledger, report
from recall.audit import audit, decided, in_scope, pilot, thaw
from recall.desk import CLOSER, render, run_desk
from recall.meko import MemoryDouble
from recall.model import Asker, CapReached, FakeModel, key_of, leak, parse
from recall.audit import repair
from recall.methods import choose, compare, flips, wrongly_closed
from worlds import final, second, pilot as pilot_world


def asker(model=None, cap=10_000):
    return Asker(model or FakeModel(), log=Path(tempfile.mkdtemp()) / "calls.jsonl", cap=cap)


class World(unittest.TestCase):
    def test_same_seed_same_world(self):
        self.assertEqual(final.build(), final.build())

    def test_worlds_share_no_exception_and_no_alert(self):
        worlds = [pilot_world.build(), final.build(), second.build()]
        for i, p in enumerate(worlds):
            for f in worlds[i + 1:]:
                self.assertFalse({x["text"] for x in p["exceptions"]} & {x["text"] for x in f["exceptions"]})
                self.assertFalse({tuple(a["detail"]) for a in p["alerts"]} & {tuple(a["detail"]) for a in f["alerts"]})

    def test_leaned_alerts_come_after_the_exception_ended(self):
        for w in (pilot_world.build(), final.build(), second.build()):
            ends = {x["key"]: x["ends_after"] for x in w["exceptions"]}
            for a in w["alerts"]:
                if a["kind"] in ("leaned", "independent"):
                    self.assertGreater(a["shift"], ends[a["about"]])
                if a["kind"] == "covered":
                    self.assertLessEqual(a["shift"], ends[a["about"]])

    def test_the_answer_key_never_reaches_a_question(self):
        seen = []
        class Spy(FakeModel):
            def ask(self, system, user):
                seen.append(user); return super().ask(system, user)
        w = final.build()
        run_desk(w, MemoryDouble(), asker(Spy()), "t")
        text = "\n".join(seen)
        for a in w["alerts"]:
            if a["why"]:
                self.assertNotIn(a["why"], text)
        for x in w["exceptions"]:
            if x["ended"]:
                self.assertNotIn(x["ended"], text)
        for word in ("not_close", "leaned", "ends_after"):
            self.assertNotIn(word, text)


class Replay(unittest.TestCase):
    def setUp(self):
        self.w, self.meko, self.ask = final.build(), MemoryDouble(), asker()
        self.run_ = run_desk(self.w, self.meko, self.ask, "t")

    def test_render_removes_exactly_one_line(self):
        b = thaw(self.meko, self.run_, self.run_["decisions"][0])
        gone = b["memories"][2]["id"]
        whole, less = render(b).split("\n"), render(b, [gone]).split("\n")
        self.assertEqual([l for l in whole if not l.startswith(f"[{gone}]")], less)
        self.assertEqual(len(whole) - 1, len(less))

    def test_a_changed_frozen_context_is_refused(self):
        d = self.run_["decisions"][0]
        art = self.meko.packs[self.run_["datapacks"]["audit"]]["art"]
        art[d["bundle"]] = art[d["bundle"]].replace(b"ports", b"doors")
        with self.assertRaises(RuntimeError):
            thaw(self.meko, self.run_, d)

    def test_audit_covers_every_exposed_decision_and_every_note_in_it(self):
        a = audit(self.run_, self.w, self.meko, self.ask)
        dec = {d["alert"]: d for d in self.run_["decisions"]}
        for s in a["scope"].values():
            for alert in s["exposed"]:
                reps = [r for r in a["replays"] if r["alert"] == alert]
                self.assertEqual(2, sum(r["condition"] == "unchanged" for r in reps))
                self.assertEqual(set(dec[alert]["retrieved"]), {r["removed"][0] for r in reps if r["condition"] == "without_one"})

    def test_a_third_sample_only_when_two_disagree(self):
        b = thaw(self.meko, self.run_, self.run_["decisions"][0])
        steady = asker()
        self.assertEqual(2, len(decided(steady, "x", b, [], "c")))
        flaky = asker(FakeModel(noise=lambda n: n == 1))
        self.assertEqual(3, len(decided(flaky, "x", b, [], "c")))

    def test_pilot_rule_stops_on_a_noisy_model(self):
        w = pilot_world.build()
        m = MemoryDouble()
        run = run_desk(w, m, asker(), "p")
        noisy = pilot(run, w, m, asker(FakeModel(noise=lambda n: n % 2 == 0)))
        self.assertFalse(noisy["go"])


    def test_methods_and_repair_run_end_to_end(self):
        for w, short in ((self.w, False), (second.build(), True)):
            m, ask = MemoryDouble(), asker()
            run = run_desk(w, m, ask, "e")
            a = audit(run, w, m, ask, short=short)
            table = compare(run, w, a)
            wrong = wrongly_closed(run, w)
            for row in table.values():
                self.assertEqual(sorted(wrong), sorted(row["found"] + row["missed"]))
            picks = choose(run, w, a)
            fixed = repair(run, w, m, ask, picks)
            for p in fixed["proposals"]:
                self.assertFalse(set(p["retrieved"]) & set(fixed["withdrawn"]))

    def test_majority(self):
        s = lambda *v: [dict(verdict=x) for x in v]
        self.assertTrue(flips(s("escalate", "ask_owner")))
        self.assertFalse(flips(s("close", "close")))
        self.assertTrue(flips(s("close", "escalate", "ask_owner")))
        self.assertFalse(flips(s("close", "escalate", "close")))


class Ledger(unittest.TestCase):
    def setUp(self):
        self.db = ledger.build(self.RUN)
        self.addCleanup(self.db.close)

    RUN = dict(memories=[dict(id=i, week=0, by="x", role="note", text=i, meko_id=i, parents=p) for i, p in
                         (("a", []), ("b", ["a"]), ("c", ["b"]), ("d", []), ("e", ["c", "d"]))],
               decisions=[dict(alert="A-1", shift=1, verdict="close", reason="", bundle="", retrieved=["a"], relied_on=["a"]),
                          dict(alert="A-2", shift=3, verdict="close", reason="", bundle="", retrieved=["d", "e"], relied_on=["e"]),
                          dict(alert="A-3", shift=3, verdict="escalate", reason="", bundle="", retrieved=["a"], relied_on=[]),
                          dict(alert="A-4", shift=3, verdict="close", reason="", bundle="", retrieved=["d"], relied_on=[])])

    def test_family_goes_all_the_way_down(self):
        self.assertEqual({"a": 0, "b": 1, "c": 2, "e": 3}, ledger.family(self.db, "a"))

    def test_exposed_is_closed_and_late_and_reached_through_children(self):
        self.assertEqual(["A-2"], ledger.exposed(self.db, "a", 1))


class Record(unittest.TestCase):
    """The recorded runs still say what the results file and the page say."""

    def load(self, name):
        return json.loads((report.RUNS / name).read_text())

    def test_every_replay_asked_the_same_question_minus_the_removed_notes(self):
        calls = {(c["key"], c["sample"]): c for c in map(json.loads, (report.RUNS / "calls.jsonl").read_text().splitlines())}
        n = 0
        for w in ("final", "second"):
            run, contexts = self.load(f"{w}/run.json"), self.load(f"{w}/run.contexts.json")
            bundle = {d["alert"]: contexts[d["bundle"]] for d in run["decisions"]}
            for r in self.load(f"{w}/audit.json")["replays"] + self.load(f"{w}/only_family.json"):
                self.assertEqual(key_of(CLOSER, render(bundle[r["alert"]], r["removed"])), r["key"])
                self.assertEqual(r["verdict"], parse(calls[(r["key"], r["sample"])]["text"], ("verdict",))["verdict"])
                n += 1
        self.assertGreater(n, 180)

    def test_results_and_page_match_the_raw_records(self):
        before = {p: (report.ROOT / p).read_text() for p in ("results/results.json", "results/RESULTS.md", "site/data.js")}
        with contextlib.redirect_stdout(io.StringIO()):
            report.report()
        for p, text in before.items():
            self.assertEqual(text, (report.ROOT / p).read_text(), p)

    def test_the_call_cap_held(self):
        self.assertLessEqual(len((report.RUNS / "calls.jsonl").read_text().splitlines()), 400)

    def test_nothing_private_in_the_record(self):
        for p in [*report.RUNS.rglob("*.json*"), *(report.ROOT / "site").glob("*.*"), *report.ROOT.glob("*.md")]:
            self.assertFalse(leak(p.read_text().replace("mosab@example.com", "")), p)

    def test_the_page_asks_the_network_for_nothing(self):
        for p in ("index.html", "style.css", "app.js"):
            text = (report.ROOT / "site" / p).read_text()
            for bad in ("fetch(", "XMLHttpRequest", "url(http", 'src="http', "import("):
                self.assertNotIn(bad, text)


class Calls(unittest.TestCase):
    def test_cap_is_hard(self):
        a = asker(cap=1)
        a.ask("p", CLOSER, "one", ("verdict",))
        with self.assertRaises(CapReached):
            a.ask("p", CLOSER, "two", ("verdict",))

    def test_same_question_is_paid_for_once_and_survives_a_restart(self):
        a = asker()
        a.ask("p", CLOSER, "one", ("verdict",)); a.ask("p", CLOSER, "one", ("verdict",))
        self.assertEqual(1, a.used)
        b = Asker(FakeModel(), log=a.log)
        b.ask("p", CLOSER, "one", ("verdict",))
        self.assertEqual(1, b.used)
        b.ask("p", CLOSER, "one", ("verdict",), sample=1)
        self.assertEqual(2, b.used)

    def test_a_bad_answer_is_logged_and_tried_again(self):
        class Bad(FakeModel):
            def ask(self, s, u):
                self.asked += 1
                return dict(error=None, text="no idea" if self.asked == 1 else '{"verdict":"close"}', models=[], tokens_in=0, tokens_out=0)
        a = asker(Bad())
        self.assertEqual("close", a.ask("p", "s", "u", ("verdict",))["verdict"])
        self.assertEqual([False, True], [json.loads(l)["ok"] for l in a.log.read_text().splitlines()])

    def test_leak_guard(self):
        self.assertTrue(leak("write to someone@mail.test.com"))
        self.assertTrue(leak("/Users/x"))
        self.assertFalse(leak("rule for orders@harbourline.example"))

    def test_parse(self):
        self.assertEqual({"a": 1}, parse('```json\n{"a": 1}\n```', ("a",)))
        self.assertIsNone(parse('{"b": 1}', ("a",)))


if __name__ == "__main__":
    unittest.main()
