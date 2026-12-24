# Recall Notice

When a car part turns out faulty, the maker recalls the right cars.
**When a shared memory turns out wrong, which decisions do you recall?**

ContextCon, theme 7: Show Your Work. Entrant: Mosab. Built with AI (Claude, by Anthropic).

Open `site/index.html`. It needs no server, no key and no network.

## The problem

AI agents on a security alert desk share a memory. One note says that a service account creates administrator accounts every night, and that this is expected. It was true. In week 3 the job was switched off, nobody told the memory, and the agents went on closing alerts because of it.

A trace shows which notes an agent was given. It does not show which note changed the answer. And deleting the wrong note is not enough, because other agents have already written it down again in their own words.

## What it does

1. **Freeze.** Every decision's exact context is stored by its SHA-256 when the decision is made.
2. **Trace the copies.** From the ended note, a SQL query follows every note written from decisions that relied on it, and so on down.
3. **Take the family away and ask again.** Same alert, same runbook page, same other notes. If the verdict changes, those notes carried it.
4. **Write the recall notice.** The decisions to reopen, the notes to withdraw, a proposed new verdict. A person approves; the program changes no decision.

## What happened

Two invented worlds, 60 alerts. In them, 11 alerts were wrongly closed after a note had ended.

| Taken out of the context | Wrong closings that change | Correct closings that change |
|---|---|---|
| The ended note alone | 1 of 11 | 0 of 13 (one saw only copies) |
| The ended note and its copies | **11 of 11** | **0 of 14** |

- **Nothing taken out:** 0 of 38 repeats changed.
- **An unrelated note taken out:** 0 of 27 changed.
- **The notes never written at all:** the first world was run again without them. The same 7 later decisions came out differently, no others.
- **The cheap rival nearly ties.** Going by what the agent said it relied on also finds 11 of 11 and costs nothing extra. It would reopen 4 correct decisions for nothing. The replay's advantage rests on those 4. The sensible use is both: citations as the shortlist, replay to confirm.

All numbers, with intervals and the other methods: [results/RESULTS.md](results/RESULTS.md). What to doubt: [NOTES.md](NOTES.md). What was fixed before each run: [PLAN.md](PLAN.md); the git history shows the order.

## How Meko is used

A local, open-source Meko (1.20261215.0). Nothing was run on Meko Cloud.

| Part | Use here |
|---|---|
| Shared memory | Exceptions, facts and shift notes, with their parents in `metadata` |
| `context_search` | One look-up per alert returns both the notes and the runbook page |
| Knowledge base | 13 runbook pages |
| Conversations with reasoning | One per alert: the verdict, the reason, the notes shown and cited, the hash of the context |
| Artifacts | The frozen contexts. A replay starts by fetching one by its hash and proving that it gives back the exact question asked |
| Two datapacks | `desk`, where the agents work, and `audit`, which they are not given |
| `memory_delete_by_id`, `memory_add` | After a recall: withdraw the family, store the correction, look up again |

Meko goes from an alert to the notes that fit it. An audit goes the other way, from a note to every decision it touched and through its copies. That is a recursive join, kept in a small SQL ledger (`sql/`). It runs on SQLite; the same files were checked on Postgres 17.

## Run it

Python 3.11 or newer, no packages.

```sh
python3 -m unittest discover -s tests     # 23 tests, no model, no server
python3 -m recall report                  # recompute every number and the page from the raw records
```

With a local Meko running (`MEKO_URL`, `MEKO_TOKEN_FILE`):

```sh
python3 -m recall dry-run                 # the whole path on real Meko with a fake model: free
python3 -m recall desk                    # the first world, then: audit, never, repair, second, only, export
```

`desk` and the commands after it use the Claude Code command line and your own subscription. Answers already in `runs/calls.jsonl` are reused, and the program stops at 400 calls. To start afresh, move `runs/` away.

## What is where

| | |
|---|---|
| `recall/desk.py` | look up, decide, freeze, hand over |
| `recall/audit.py` | replay with notes taken out; repair |
| `recall/methods.py` | the ways of choosing what to reopen |
| `recall/report.py` | every number, from `runs/` |
| `worlds/` | the invented alerts and the hidden answer key |
| `runs/` | raw records: all 384 calls, every decision, replay and frozen context |

## Prior work

- [ContextCite](https://arxiv.org/abs/2409.00729) (Cohen-Wang and others): finds which parts of a context led to an answer by leaving parts out. The replay is a simple form of that idea.
- [Reasoning Models Don't Always Say What They Think](https://arxiv.org/abs/2505.05410) (Chen and others, Anthropic): models often do not mention a hint they used. It is the reason citations are tested here and not trusted. In these runs the citations turned out to be fairly good.
- Two other ContextCon entries work near this problem: [OneWitness](https://github.com/duolaAmengweb3/onewitness), on how a bad note spreads, and [Rearview](https://github.com/faazkhn/rearview), which re-judges old decisions when a new pattern is learned.

New here: testing which shared memory caused a decision with the agents' own model, following its copies, and turning the answer into a list of decisions to reopen.

Code: Apache 2.0. Fonts in `site/fonts`: SIL Open Font License.
