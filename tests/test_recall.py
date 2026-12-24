"""Run with: python3 -m unittest discover -s tests   (no model, no server, no network)"""
import contextlib, io, json, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from recall import ledger, report
from recall.audit import audit, decided, pilot, recall
from recall.desk import CLOSER, STYLES, render, run_desk
from recall.meko import Meko, MekoError, MemoryDouble
from recall.model import CAP, Asker, CapReached, FakeModel, key_of, leak, parse
from recall.methods import compare, wrongly_closed
from recall.notice import as_text, explain, from_meko, notice
from recall.trace import NoRun, flips, read_run, recall_list, thaw
from tests.check_lead import count
from worlds import final, second, third, pilot as pilot_world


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
        run_desk(third.build(), MemoryDouble(), asker(Spy()), "u", "open", extra=third.build()["ordinary"])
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
        run_desk(self.w, self.meko, self.ask, "t")
        self.run_ = read_run(self.meko, "t")

    def test_render_removes_exactly_one_line(self):
        b = thaw(self.meko, self.run_, self.run_["decisions"][0], CLOSER)
        gone = b["memories"][2]["id"]
        whole, less = render(b).split("\n"), render(b, [gone]).split("\n")
        self.assertEqual([l for l in whole if not l.startswith(f"[{gone}]")], less)
        self.assertEqual(len(whole) - 1, len(less))

    def test_a_changed_frozen_context_is_refused(self):
        d = self.run_["decisions"][0]
        art = self.meko.packs[self.run_["datapacks"]["audit"]]["art"]
        art[d["bundle"]] = art[d["bundle"]].replace(b"ports", b"doors")
        with self.assertRaises(RuntimeError):
            thaw(self.meko, self.run_, d, CLOSER)

    def test_every_decision_keeps_its_plan_reason_and_token_counts_in_meko(self):
        for d in self.run_["decisions"]:
            self.assertTrue(d["plan"] and d["reason"] and d["tokens_in"] and d["tokens_out"])
            self.assertTrue(d["meko_log"]["agrees"])

    def test_a_search_log_that_differs_from_the_desks_account_is_noticed(self):
        for c in self.meko.packs["recall-t-desk"]["conv"].values():
            if c["searches"]:
                c["searches"][0]["memories"] = ["someone else"]
        self.assertFalse(any(d["meko_log"]["agrees"] for d in read_run(self.meko, "t")["decisions"]))

    def test_audit_covers_every_exposed_decision_and_every_note_in_it(self):
        a = audit(self.meko, "t", self.w, self.ask)
        dec = {d["alert"]: d for d in self.run_["decisions"]}
        for s in a["scope"].values():
            for alert in s["exposed"]:
                reps = [r for r in a["replays"] if r["alert"] == alert]
                self.assertEqual(2, sum(r["condition"] == "unchanged" for r in reps))
                self.assertEqual(set(dec[alert]["retrieved"]), {r["removed"][0] for r in reps if r["condition"] == "without_one"})

    def test_a_third_sample_only_when_two_disagree(self):
        b = thaw(self.meko, self.run_, self.run_["decisions"][0], CLOSER)
        self.assertEqual(2, len(decided(asker(), "x", b, [], "c", CLOSER)))
        self.assertEqual(3, len(decided(asker(FakeModel(noise=lambda n: n == 1)), "x", b, [], "c", CLOSER)))

    def test_pilot_rule_stops_on_a_noisy_model(self):
        w, m = pilot_world.build(), MemoryDouble()
        run_desk(w, m, asker(), "p")
        about = {a["id"]: a["about"] for a in w["alerts"]}
        self.assertFalse(pilot(read_run(m, "p"), m, asker(FakeModel(noise=lambda n: n % 2 == 0)), about=about)["go"])

    def test_desk_audit_recall_end_to_end(self):
        for module, style, repeats in ((final, "strict", "full"), (second, "strict", "short"), (third, "open", "single")):
            w, m, ask = module.build(), MemoryDouble(), asker()
            run_desk(w, m, ask, "e", style, extra=w.get("ordinary", ()))
            audit(m, "e", w, ask, style, repeats)
            recall(m, "e", w, ask, style)
            run, a, items = from_meko(m, "e")
            wrong = wrongly_closed(run, w)
            for row in compare(run, w, a).values():
                self.assertEqual(sorted(wrong), sorted(row["found"] + row["missed"]))
            gone = {s["memory"] for s in a["steps"] if s["step"] == "withdraw"}
            self.assertEqual({i for s in a["scope"].values() for i in s["family"]}, gone)
            for r in a["again"]:
                self.assertFalse(set(r["retrieved"]) & gone)
            self.assertEqual(sorted({r["alert"] for n in items for r in n["reopen"]}), sorted(r["alert"] for r in a["again"]))
            if style == "open":  # shared through collective memory, corrected there too
                self.assertEqual(7, sum(x["collective"] for x in run["memories"]))
                self.assertEqual(3, sum(t.startswith("Correction") for t in m.collective(run["datapacks"]["desk"]).values()))
                self.assertTrue(all(s["state"] in ("taught", None) for s in a["steps"] if s["step"] == "gap"))

    def test_a_stopped_recall_carries_on(self):
        w, m, ask = third.build(), MemoryDouble(), asker()
        run_desk(w, m, ask, "s", "open")
        audit(m, "s", w, ask, "open", "single")
        whole, n = m.delete_memory, [0]
        def fails_once(*a):
            n[0] += 1
            if n[0] == 2:
                raise MekoError("gone away")
            return whole(*a)
        m.delete_memory = fails_once
        with self.assertRaises(MekoError):
            recall(m, "s", w, ask, "open")
        recall(m, "s", w, ask, "open")
        steps = from_meko(m, "s")[1]["steps"]
        self.assertEqual(3, sum(s["step"] == "correct" for s in steps))
        with self.assertRaises(RuntimeError):
            recall(m, "s", w, ask, "open")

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

    def test_the_sentence_at_the_top_counted_independently(self):
        n, s = count(), json.loads((report.ROOT / "results/results.json").read_text())["settings"][0]
        self.assertEqual((n["wrong"], n["saw_copy"], n["changed_alone_with_copy"], n["changed_family"]), (s["wrong"], s["saw_copy"], s["original_with_copy"]["k"], s["family"]["k"]))

    def test_what_meko_holds_is_what_was_first_recorded(self):
        same = ("alert", "verdict", "reason", "retrieved", "relied_on", "bundle", "key", "call")
        for old, new in (("final", "first"), ("second", "second")):
            run, meko = self.load(f"{old}/run.json"), self.load(f"meko/{new}.json")
            self.assertEqual([[d[k] for k in same] for d in run["decisions"]], [[d[k] for k in same] for d in meko["run"]["decisions"]])
            rows = lambda a: sorted((r["alert"], r["condition"], r["removed"], r["sample"], r["verdict"], r["call"]) for r in a["replays"])
            self.assertEqual(rows(self.load(f"{old}/audit.json")), rows(meko["audit"]))

    def test_third_run_and_open_check_against_the_raw_answers(self):
        calls = {c["n"]: c for c in map(json.loads, (report.RUNS / "calls.jsonl").read_text().splitlines())}
        d, closer = self.load("meko/third.json"), STYLES["open"]["closer"]
        contexts = {x["alert"]: d["contexts"][x["bundle"]] for x in d["run"]["decisions"]}
        for r in d["audit"]["replays"]:
            self.assertEqual(key_of(closer, render(contexts[r["alert"]], r["removed"])), r["key"])
        answers = d["run"]["decisions"] + d["audit"]["replays"] + d["audit"]["again"] + [a for arm in self.load("open-check.json")["arms"] for x in arm["decisions"] for a in x["answers"]]
        for r in answers:
            self.assertEqual((r["key"], r["verdict"]), (calls[r["call"]]["key"], parse(calls[r["call"]]["text"], ("verdict",))["verdict"]))
        self.assertGreater(len(answers), 200)

    def test_the_call_cap_held(self):
        self.assertLessEqual(len((report.RUNS / "calls.jsonl").read_text().splitlines()), CAP)

    def test_nothing_private_in_the_record(self):
        for p in [*report.RUNS.rglob("*.json*"), *(report.ROOT / "site").glob("*.*"), *report.ROOT.glob("*.md")]:
            self.assertFalse(leak(p.read_text().replace("mosab@example.com", "")), p)

    def test_the_page_asks_the_network_for_nothing(self):
        for p in ("index.html", "style.css", "app.js"):
            text = (report.ROOT / "site" / p).read_text()
            for bad in ("fetch(", "XMLHttpRequest", "url(http", 'src="http', "import("):
                self.assertNotIn(bad, text)


class Ways(unittest.TestCase):
    def test_a_missing_meko_is_explained(self):
        for m, words in ((lambda: Meko("http://127.0.0.1:9/mcp", "x").version(), "meko start"), (lambda: Meko("https://example.com/mcp", "x"), "local Meko only")):
            with self.assertRaisesRegex(MekoError, words):
                m()

    def test_a_run_that_is_not_there_says_how_to_get_it(self):
        with self.assertRaisesRegex(NoRun, "recall restore third"):
            read_run(MemoryDouble(), "third")

    def test_one_decision_in_words(self):
        d = json.loads((report.RUNS / "meko/third.json").read_text())
        text = explain(d["run"], d["audit"], "A-503")
        for part in ("1. ASKED", "2. CAME BACK", "3. CONCLUDED", "4. WHAT CARRIED IT", "collective memory", "without nothing: Close"):
            self.assertIn(part, text)
        self.assertIn("A-503", as_text(notice(d["run"], d["audit"])))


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
