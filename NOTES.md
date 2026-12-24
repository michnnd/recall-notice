# Notes and limits

**Small numbers.** 11 wrong closings, 14 correct ones that saw the same notes, one small model. "0 of 38" is still compatible with a true rate of up to about 9%. The gap between replaying and citing is 4 decisions.

**Written by its own judge.** The worlds, the answer key, the prompts and the code all come from the same author, an AI. The alerts are short and clean; real ones are not. The closer is told to close only when something explains the activity, which makes a missing note matter. A looser instruction could give weaker effects.

**The copies are traced through citations.** A note's parents are the notes cited in the decisions it was based on. If agents cite badly, copies are missed. In these runs every note that names an ended subject was traced, but that is a check by name, and it would not catch a copy that avoids the name.

**The first idea was too simple.** The plan was to remove one memory. That worked in the pilot (9 of 10) and mostly failed in the first world (1 of 7), because copies had been made by then. The whole-family method was in the plan from the start, but it moved from a refinement to the main result.

**Added after seeing results, and marked so:** the "only the family" test; the "cite, then replay" combination; the second world as a whole. The second world has a larger share of alerts with a verified record, the kind on which the methods differ, so its totals should not be compared directly with the first.

**Blind spot.** Two independent notes that are each enough. Removing either family alone would change nothing. It did not come up here: every wrong closing changed when one family was removed.

**A changed verdict is not a wrong verdict.** The replay says a note carried the decision. That the note had ended is something a person must tell it. The date limit (only decisions after the ending) comes from that person too.

**Not all of it is an agent.** Looking up and auditing are plain code. The closer and the shift lead are model calls.

**What the model was sent.** Each call used no tools, no MCP servers, no settings and no memory files, from an empty folder. The Claude Code command line still adds a line saying it is an agent, the date, and the email address of the signed-in account to every request. No setting was found that removes it. It goes to the model provider, which already holds the account; it is not in this repository, and every answer was checked for addresses before being saved. It also means the frozen context is the part this project controls, not every byte of the request.

**No temperature setting** is available this way, so each question was simply repeated.

**Meko.** Local, open-source version only. Not used: promotion to collective memory, self-learning tools, Meko Cloud, its hosted Postgres. The two datapacks are kept apart by configuration, not by separate keys. No statement is made here about Meko's speed or search quality.

**Calls.** 384 of 400: 379 answers used, plus 5 set-up checks whose answers were not kept.
