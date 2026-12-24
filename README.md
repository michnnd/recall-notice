# Recall Notice

**We deleted the bad memory. Nothing changed. It had already been copied.**

AI agents on a security alert desk share one memory, kept in [Meko](https://github.com/yugabyte/meko). One fact in it goes out of date, nobody tells the agents, and they go on closing alerts because of it. Recall Notice reads Meko's record of every decision, follows the copies of the bad memory, asks each decision again without them, and writes the list of decisions to reopen.

That is 0 of 10 decisions in our first two runs. With looser instructions, a third run changed 3 of 7. Deleting the copies too changed every wrong closing in all three.

ContextCon, theme 7: Show Your Work. Entrant: Mosab. Built with AI (Claude, by Anthropic).

**Live page:** https://michnnd.github.io/recall-notice/site/ · **Film (3:18):** [video/recall-notice.mp4](video/recall-notice.mp4) · **Slides:** [deck/recall-notice.pdf](deck/recall-notice.pdf)

Or open `site/index.html` from a copy. It needs no server, no account and no network. The first alert it shows, A-503, is from the third run, the one recorded in Meko from the start; the headline is from the first two. In A-503, too, deleting only the original changed nothing.

## What we found

In the first two runs, 11 alerts were closed by mistake after a fact had gone out of date. Ten of those decisions had also seen a copy: a note in which another agent had written the same fact down again.

- **Deleting the original changed 0 of those 10.**
- Deleting the original and its copies changed 11 of 11 wrong closings, and 0 of 14 correct ones.

`python3 tests/check_lead.py` counts this again from the raw records, with none of the project's own code.

**Did our instructions cause it?** The first closer prompt says "If nothing explains the activity, do not close it", so taking every explanation away nearly forces a change. The shift lead was asked for notes "so that later shifts can handle similar alerts faster", which invites copying. So we removed both, removed the closing rules from the reference pages, fixed the pass mark, and asked again:

| Setting | Closed by mistake | Changed without the original, if a copy was seen | Changed without the copies too | Correct closings changed | Repeats changed |
|---|---|---|---|---|---|
| Runs 1 and 2, first instructions, Haiku 4.5 | 11 | 0 of 10 | **11 of 11** | 0 of 14 | 0 of 38 |
| Same decisions, open instructions, Haiku 4.5 | 10 | 0 of 9 | **10 of 10** | 0 of 14 | 0 of 10 |
| Same decisions, open instructions, Sonnet 5.6 | 11 | 2 of 10 | **11 of 11** | 0 of 14 | 0 of 11 |
| Run 3, open instructions from the first alert on, Haiku 4.5 | 8 | 3 of 7 | **8 of 8** | 0 of 4 | 0 of 12 |

One of run 3's 8, A-504, is a different kind of mistake. The old fact was about build servers, and this alert is on a finance server that it never covered, so going out of date does not explain it: the agent stretched the fact. Without A-504, run 3 reads 7 closed by mistake, 2 of 6 and 7 of 7.

The copies finding held everywhere. "Deleting the original changes nothing" got weaker in run 3. With open instructions, almost every new verdict is "ask the owner", not "escalate".

**The cheap rival nearly ties.** Going by what the agent says it relied on also finds every wrong closing, for free. It would reopen 4 of 14, 8 of 14, 2 of 14 and 3 of 4 correct ones. Use it as the shortlist and ask again only about those.

All numbers: [results/RESULTS.md](results/RESULTS.md). What to doubt: [NOTES.md](NOTES.md). What was fixed before each run: [PLAN.md](PLAN.md); the git history shows the order.

## What Meko does that a file could not

| Meko | Use here |
|---|---|
| Collective memory (`memory_promote`) | The seven standing exceptions are promoted, so every agent finds them. The desk agents find them there; the recall withdraws them there and promotes the corrections |
| Shared memory (`memory_add`, `context_search`) | The shift lead's notes, among 150 ordinary facts. Each alert is a search over all of it, and over the reference pages |
| Its own search log | Meko records each search itself, whatever the agent says. Ordinary notes match by ID: all 151 that the desk says it was shown in run 3 are in the log. Collective notes, the outdated originals among them, match only by count, because the log gives a number for them and no IDs |
| Conversations with `plan` and `reasoning` | One per alert: what was asked, what came back, the verdict and why. One per audit: each question asked again and its answer |
| Artifacts | The exact text each agent read, stored under its SHA-256. An audit starts by fetching it and proving that it gives back the recorded question |
| Context gaps | Meko lists questions it answered poorly; the correction is taught there |

**The notice is built from Meko alone.** `python3 tests/check_meko_alone.py` copies the project without a single record file and rebuilds the notice and one explained decision from Meko.

What did not work, or is not there:

- **Corrections did not reach the agents.** After the recall in run 3, only 3 of 8 new look-ups found the correction. No withdrawn note came back, and 7 of 8 alerts were no longer closed, but A-401 was closed again with the correction in view.
- Once a note is deleted, Meko's own screen for an old decision no longer shows it: for A-503 the log names five ordinary notes, and the screen now lists two of them. (The original is not among the five; it came separately, from collective memory.) The saved context is what keeps the decision explainable after a recall.
- The gap list called our questions "weak" both before and after the recall, so it did not notice the difference.
- The local version offers no `track_token_usage` and no self-learning tools. Token counts are kept in each turn's metadata; on a Meko that has the tool, the code calls it. That call has not been tested.
- A promoted memory can only be withdrawn over REST, not by an agent's tool.
- Following copies is a recursive query. The local Meko gives no SQL access, so it runs beside it on SQLite, built from Meko each time (`sql/`). `tests/check_postgres.py` runs the same files on a real Postgres and compares: on 17.12, all nine outdated facts of the three runs gave the same copies and the same decisions as SQLite and as the audit in Meko.

## One decision in two minutes

On the page: "A-503, explained from its trace in Meko". In a terminal, with the run in your Meko:

```sh
python3 -m recall explain third A-503
```

## Run it

Python 3.11 or newer, no packages. No account and no key for any of this.

**Without Meko**

```sh
python3 -m unittest discover -s tests -t .   # no model, no server
python3 -m recall report                     # recompute every number and the page from the records
python3 tests/check_lead.py                  # the sentence at the top, counted independently
```

**Run it on your own Meko.** macOS on Apple Silicon, or Linux.

The usual way is Meko's own installer, which sets it up as a login service:

```sh
curl -fsSL https://mekodata.ai/install.sh | sh
export MEKO_TOKEN=$(meko token)              # the default address is http://127.0.0.1:7777/mcp
```

This project was recorded the other way, in one folder that you can delete afterwards. Use the file for your system (`darwin-arm64`, `linux-x64` or `linux-arm64`):

```sh
V=1.20261215.0
curl -fLO https://github.com/yugabyte/meko/releases/download/meko-v$V/meko-$V-darwin-arm64.tar.gz
tar xzf meko-$V-darwin-arm64.tar.gz
MEKO_SECRETS=file ./meko-$V/bin/meko serve --data-dir "$PWD/meko-data" --port 7793
```

and in a second terminal:

```sh
export MEKO_URL=http://127.0.0.1:7793/mcp
export MEKO_TOKEN=$(cat meko-data/client.token)
```

Then:

```sh
python3 -m recall restore third              # puts the recorded run into your Meko; no model is asked
python3 -m recall explain third A-503
python3 -m recall notice third
python3 tests/check_meko_alone.py            # the same notice, from a copy with no records
python3 -m recall dry-run                    # the whole path with a fake model
```

`restore` really runs each search, but hands the desk the recorded context, because Meko's ranking can differ a little from one store to the next. It says how many searches came back the same.

**Asking a model again.** `third` and `open-check` use the Claude Code command line and your own subscription. Answers already in `runs/calls.jsonl` are reused, and the program stops at 644 calls. To start afresh, move `runs/` away.

## What is where

| | |
|---|---|
| `recall/desk.py` | look up, decide, freeze, hand over |
| `recall/trace.py` | read a run back out of Meko |
| `recall/audit.py` | ask again with notes taken out; the recall |
| `recall/notice.py` | the notice, and one decision explained |
| `recall/opencheck.py`, `recall/robust.py` | the same decisions with open instructions, on two models; the table above |
| `recall/report.py` | every number, from `runs/` |
| `worlds/` | the invented alerts and the hidden answer key |
| `video/recall-notice.mp4` | the film, 3:18, captions and real screens, no sound; `film.cjs` makes it |
| `deck/recall-notice.pdf` | nine slides; `make.cjs` prints them from `deck.html` |
| `runs/` | all 615 model calls, and each run as read back from Meko (`runs/meko/`) |

## Prior work

- [ContextCite](https://arxiv.org/abs/2409.00729) (Cohen-Wang and others): finds which parts of a context led to an answer by leaving parts out. Asking again without a note is a simple form of that idea.
- [Reasoning Models Don't Always Say What They Think](https://arxiv.org/abs/2505.05410) (Chen and others, Anthropic): models often do not mention a hint they used. It is the reason citations are tested here and not trusted. In these runs they turned out to be fairly good.
- Two other ContextCon entries work near this problem: [OneWitness](https://github.com/duolaAmengweb3/onewitness), on how a bad note spreads, and [Rearview](https://github.com/faazkhn/rearview), which re-judges old decisions when a new pattern is learned.

New here: testing which shared memory caused a decision with the agents' own model, following its copies, and turning the answer into a list of decisions to reopen.

Code: Apache 2.0. Fonts in `site/fonts`: SIL Open Font License.
