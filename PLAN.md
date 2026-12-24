# Plan, written before the model was asked anything about these worlds

**Question.** When a shared memory turns out to be out of date, which closed decisions should be reopened?
**Claim to test.** Asking the same question again with that memory taken out finds them better than the trace (what was looked up) or the agent's own account (what it says it used).

## Stop rule (pilot world)
Ten closed decisions, each explained by one exception. Ask again with the exception removed, twice with nothing removed, once with an uncited note removed.
Go on only if **at least 4 of 10** stop being closed without the exception **and at most 1 of 10** changes when nothing was removed.
If it fails, the alerts may be redesigned once. If it fails again, stop and report.

## Recorded world
36 alerts, 5 weekly shifts, 7 exceptions. Three of them end (two after shift 2, one after shift 3). The agents are never told.
The pilot and the recorded world share the prompts, the runbook and the code, but no exception and no alert.

## Definitions
- **Flip:** a closed decision that is not closed when asked again (`ask_owner` or `escalate`).
- **Family:** the ended memory plus every note written from decisions that cited it, or cited its descendants. The shift lead names the alerts each note comes from; the closer names the notes it relied on.
- **In scope:** decisions closed after the memory ended that saw the memory or its family. Every method below gets the same date limit.
- **Replayed:** two samples without the memory, a third if they disagree about closing; the majority counts.
- **Should be reopened:** the hidden answer key says the alert should not have been closed.

## Ways of choosing what to reopen
| Name | Reopen a decision if |
|---|---|
| Same name | the alert text contains the memory's main name (plain text search) |
| Looked up | the memory was among the notes shown |
| Cited | the closer listed it as relied on |
| Asked | asked afterwards, the model lists it as a note its verdict depended on |
| Replayed | the verdict flips without it |

The last four are also run with the whole family in place of the one memory.

## Controls
1. Nothing removed, two repeats of every decision in scope.
2. Every other note shown is also removed, one at a time. Notes outside the ended families that the closer did not cite are the "unrelated" group.
3. The same five shifts with the three ended memories never written.

## What would count against the claim
- Flips without the memory are not clearly more common than flips with nothing removed or an unrelated note removed.
- "Looked up", "Cited", "Asked" or "Same name" does as well as "Replayed". Then the cheaper method is the right one, and we say so.

Expected blind spot: two notes that are each enough. Removing either one changes nothing.

## Budget
Model `claude-haiku-4-5` through the Claude Code command line. At most 400 calls in all, every call logged.

---

# Addendum, written after the first recorded world, before any model call on the second

**What the first world showed** (runs/final): taking out the ended memory alone flipped 1 of 7 wrong decisions; taking out its whole family flipped 7 of 7. "Cited" also found all 7, but wanted 2 correct decisions reopened that "Replayed, whole family" left alone. Two decisions are too few to say the methods differ.

**So a second world** (`worlds/second.py`): 24 new alerts, 4 shifts, 3 new endings. Same prompts, runbook, code and definitions.
One thing is different on purpose: alerts that a verified record explains anyway are 4 of 24 instead of 3 of 36, because that is the only kind on which the methods disagreed. **Read the counts for each kind of alert, not only the totals.**

Fewer repeats, to stay inside the 400 calls: one unchanged repeat, one sample without the ended memory alone, two (or three) without the family, one "asked" question. Unrelated notes are not removed one by one again. If calls run short, the sample without the ended memory alone is dropped first.

**Reading it.** The claim "replaying the family reopens fewer correct decisions than going by citations" is supported only if, in this world too, "Cited" flags at least one correct decision that "Replayed, whole family" does not, and "Replayed, whole family" finds at least as many wrong ones. Otherwise we report that citations did as well.

**Repair** (first world): after the recall, withdraw each family in Meko, store the correction, look each recalled alert up again and ask for a fresh verdict. Success is a verdict other than "close". The result is a proposal; the old decision is not changed.

---

# Added after both worlds were read

**One more control: "only the family".** Taking out a family removes up to four of the five notes shown. Perhaps any verdict would change with so little left. So for each decision that flipped, do the opposite: keep the family and take out every other note, one sample each. If the family carried the verdict, the alert is closed again. This control was thought of after the results were known, and is marked so wherever it is reported.

---

# Third round, written before any of its model calls

**The objection.** The closer was told "if nothing explains the activity, do not close it", and the runbook pages say "otherwise escalate". Take away every explanation and a changed verdict is nearly forced. And the shift lead was asked for notes "so that later shifts can handle similar alerts faster", which invites copying. So the result may come from the instructions.

**Budget.** At most 260 more calls, 644 in all. Second model: `claude-sonnet-5-6`.

## A. The same decisions, without the pressure
The 25 closed decisions in scope from both worlds, same frozen contexts, with two changes: an open prompt (`prompts/closer-open.md`: "use your own judgement", both kinds of mistake are costly) and reference pages with no rule about when to close or escalate (`runbook-open/`).
Two arms: Haiku 4.5 and Sonnet 5.6. In each, one sample of: everything shown (all 25), a repeat of that (the 11 wrong closings), without the original (the 11), without the family (all, once per family).
- A decision counts only if the arm closes it with everything shown. That count is reported.
- **The effect survives in an arm** if, among the wrong closings it still closes, at least half are no longer closed without the family, and no more than one in ten changes in the repeat.
- **"Deleting the original changes nothing" survives** if, among those that had also seen a copy, at most one in five changes without the original.
- Whatever comes out is published in the same table as the first result.

## B. A third run, built on Meko
The 36 alerts of the first world again, Haiku 4.5, with the open prompt, the open pages, and a shift lead simply asked for notes about the shift (`prompts/lead-open.md`). The seven exceptions are **promoted into collective memory** before the first shift, and 150 ordinary facts about the company are added, so that memory has to be searched.
Everything the audit needs is read back from Meko. For each closed decision in scope: one unchanged repeat, one without the original, one without the family.
Then the recall: withdraw the original from collective memory and its copies from shared memory, ask Meko the question again and see whether it records a gap, teach it the correction, promote that, and ask again about the recalled alerts.
**What could go wrong and will be reported:** no copies are written when nobody asks for time-saving notes; verdicts no longer depend on notes; the promoted note is not found.

### Details fixed before the first call of the third round
- Order: B first, then A on Haiku, then A on Sonnet.
- In A, the repeat and the two "without" questions are asked only for decisions the arm closes with everything shown. The others cannot count either way, so nothing is asked about them.
- The 150 ordinary facts are in `worlds/third.py`.
- In B, collective memory is listed before ordinary notes. Every question in the audit is asked once (no third samples), to stay inside the budget.
- In B, Meko is asked "Is activity from ... expected?" before and after the withdrawal, and its own judgement of the answer is recorded.
