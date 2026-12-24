# Notes and limits

**Small numbers.** 11 wrong closings in runs 1 and 2 and 8 in run 3, two models from one maker. "0 of 38" is still compatible with a true rate of up to about 9%. In the open check the questions are the same 25 decisions asked again, not new cases.

**Written by its own judge.** The worlds, the answer key, the prompts and the code all come from the same author, an AI. The alerts are short and clean; real ones are not.

**The first instructions pushed towards the result.** The closer was told not to close an alert that nothing explains, and the shift lead was asked for notes that make similar alerts faster. The third round takes both out. The family result held; "deleting the original changes nothing" fell from 0 of 10 changed to 3 of 7 in run 3. The new verdicts are also milder: "ask the owner" almost every time, often with a harmless guess as the reason.

**Copies carry other things too.** In run 3 one note repeats three exceptions at once and another mixes svc-ledger with a finance workbook. Withdrawing them removes something true as well.

**One of run 3's 8 wrong closings is of another kind.** A-504 is about fin-app-02, which is not a build server, so the svc-ledger fact never covered it, in date or not. The agent stretched the fact. It is counted because the alert should not have been closed and the replay names what carried it, but "went out of date" does not explain it. Without it run 3 has 7 wrong closings: 2 of 6 changed without the original, 7 of 7 without the family. Runs 1 and 2 have no such case among their 11.

**What Meko's search log does and does not confirm.** It names the ordinary notes a search returned, and all 151 the desk says it was shown in run 3 are there. For collective notes and reference pages it gives only one number. That number matches in 36 of 36 look-ups, but the log cannot confirm which collective notes came back, and the outdated originals were collective. For those the evidence is the desk's own record and the saved text. Meko has a setting, "Keep call contents", that would have stored what each call returned for seven days; it was off during our runs.

**Corrections are the weak part.** In run 3 only 3 of 8 new look-ups found the correction. The recall works because the wrong notes are gone, not because the right one arrived.

**The copies are traced through citations.** A note's parents are the notes cited in the decisions it was based on. If agents cite badly, copies are missed. In these runs every note that names an ended subject was traced, but that is a check by name, and it would not catch a copy that avoids the name.

**The first idea was too simple.** The plan was to remove one memory. That worked in the pilot (9 of 10) and mostly failed in the first run (1 of 7), because copies had been made by then. The whole-family method was in the plan from the start, but it moved from a refinement to the main result.

**Added after seeing results, and marked so:** the "only the family" test; the "cite, then replay" combination; the second world as a whole. The second world has a larger share of alerts with a verified record, the kind on which the methods differ, so its totals should not be compared directly with the first.

**Blind spot.** Two independent notes that are each enough. Removing either family alone would change nothing. It did not come up here: every wrong closing changed when one family was removed.

**A changed verdict is not a wrong verdict.** The replay says a note carried the decision. That the note had ended is something a person must tell it. The date limit (only decisions after the ending) comes from that person too.

**Not all of it is an agent.** Looking up and auditing are plain code. The closer and the shift lead are model calls.

**What the model was sent.** Each call used no tools, no MCP servers, no settings and no memory files, from an empty folder. The Claude Code command line still adds a line saying it is an agent, the date, and the email address of the signed-in account to every request. No setting was found that removes it. It goes to the model provider, which already holds the account; it is not in this repository, and every answer was checked for addresses before being saved. It also means the frozen context is the part this project controls, not every byte of the request.

**No temperature setting** is available this way, so each question was simply repeated.

**Meko.** Local, open-source version only; nothing here was run on Meko Cloud or its hosted Postgres. The desk and audit datapacks are kept apart by configuration, not by separate keys. The copy-following SQL was checked on a separate local Postgres 17.12, not on a Postgres inside Meko. No statement is made about Meko's speed or search quality.

**Runs 1 and 2 were recorded before the audit lived in Meko.** They were put back into Meko later from the record, without asking a model. Their searches were run again; 18 of 36 and 18 of 24 came back exactly the same, and for the others the recorded context was used. A test checks that what Meko now holds equals the first record. Run 3 was recorded in Meko directly.

**One stop.** The recall of run 3 stopped halfway on an error of ours: a note that belonged to two families was withdrawn twice. No recalled alert had been asked again by then. The code was corrected and carried on from the steps already stored in Meko.

**Calls.** 384 in the first two rounds, 231 in the third (of 260 allowed): 615 of 644.
