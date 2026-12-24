"use strict";
// Everything shown is read from data.js, which python3 -m recall report writes from the raw records.
const D = window.RECALL, R = D.results;
const $ = (id) => document.getElementById(id);
const say = { close: "Closed", ask_owner: "Ask the owner", escalate: "Escalate" };
const model = { "claude-haiku-4-5": "Haiku 4.5", "claude-sonnet-5-6": "Sonnet 5.6" };
const small = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];
const num = (n) => small[n] ?? String(n);
const cap = (s) => s[0].toUpperCase() + s.slice(1);
const count = (n, one, many) => `${num(n)} ${n === 1 ? one : many || one + "s"}`;
const of = (r) => `${r.k} of ${r.n}`;

function el(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k === "on") Object.entries(v).forEach(([e, f]) => n.addEventListener(e, f));
    else if (k === "class") n.className = v;
    else n.setAttribute(k, v === true ? "" : v);
  }
  n.append(...kids.flat().filter((x) => x != null && x !== false));
  return n;
}
const fill = (node, ...kids) => node.replaceChildren(...kids.flat().filter((x) => x != null && x !== false));
const para = (...t) => el("p", {}, ...t);

const S = { world: D.worlds[0], id: null, gone: [], ended: null, method: "replayed_family" };
const decision = () => S.world.decisions.find((d) => d.id === S.id);
const shown = (d, e) => d.notes.filter((m) => m in e.family);
const families = (d) => S.world.ended.filter((e) => d.shift > e.after && shown(d, e).length).sort((a, b) => shown(d, b).length - shown(d, a).length);
const recorded = (d, ids) => d.replays[[...ids].sort().join("+")];
// Closed by mistake, but not because a note went out of date: the note never covered this alert.
const stretched = (d) => d.kind === "adjacent" && S.world.wrong.includes(d.id);
const majority = (answers) => answers.filter((a) => a[0] !== "close").length * 2 > answers.length;
const chosen = (w, m) => [...new Set(Object.values(w.picks).flatMap((p) => p[m]))].sort();
const when = (m) => (m.week ? `written in week ${m.week}` : "written before week 1");
const who = (m) => m.by.replace(/, shift \d+$/, "");

// Copies are named by what they were written from. The colour only follows their order in time.
const order = (e) => Object.keys(e.family).sort((a, b) => S.world.memories[a].week - S.world.memories[b].week || e.family[a] - e.family[b]);
const colour = (e, id) => `g${Math.min(order(e).indexOf(id), 3)}`;
function copyName(e, id) {
  if (id === e.memory) return "The original";
  const from = S.world.memories[id].parents.filter((p) => p in e.family && p !== id), copies = from.filter((p) => p !== e.memory).length;
  const others = copies === 1 ? "an earlier copy" : `${num(copies)} earlier copies`;
  return `Copy, written from ${from.includes(e.memory) ? "the original" + (copies ? ` and ${others}` : "") : others}`;
}

/* ---------- one decision ---------- */
function drawPicker() {
  fill($("pick"), D.worlds.map((w) => el("optgroup", { label: `${w.label}: ${w.decisions.length} alerts` },
    w.decisions.map((d) => el("option", { value: `${w.name}/${d.id}` }, `${d.id}  ${d.title}`)))));
}

function open(name, id, scroll) {
  const next = D.worlds.find((w) => w.name === name), changed = S.world !== next;
  S.world = next; S.id = id; S.gone = [];
  $("pick").value = `${name}/${id}`;
  const f = families(decision())[0];
  if (changed || !S.ended) S.ended = (f || next.ended[0]).key;
  if (f && !shown(decision(), next.ended.find((e) => e.key === S.ended)).length) S.ended = f.key;
  drawSheet(); drawDesk(); drawTrace(); drawFamily(); drawRecall(); drawNotice();
  history.replaceState(null, "", `#${name}/${id}`);
  if (scroll) $("desk").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}

function step(by) {
  const all = D.worlds.flatMap((w) => w.decisions.map((d) => [w.name, d.id]));
  const at = all.findIndex(([n, id]) => n === S.world.name && id === S.id);
  open(...all[(at + by + all.length) % all.length]);
}

const page = (t) => t.replace(/^Document:.*\nSection:.*\n+/, "");
function drawSheet() {
  const d = decision();
  fill($("sheet"),
    el("p", { class: "no" }, `ALERT ${d.id}, ${S.world.label.toUpperCase()}, WEEK ${d.shift}`), el("h2", {}, d.title),
    el("div", { class: "detail" }, d.detail.map((t) => para(t))),
    el("details", {}, el("summary", {}, "Reference page the agent was shown"), d.runbook.map((t) => para(page(t)))));
}

function comment(d, answers) {
  const fams = families(d), gone = S.gone;
  if (!Object.keys(d.replays).length) {
    return d.verdict === "close" ? "Every note shown was still true, so there was nothing to test." : "This alert was not closed, so there is nothing to reopen.";
  }
  if (!gone.length) {
    const f = fams[0], n = shown(d, f).length;
    if (stretched(d)) return `The note about ${f.name} never covered this alert: ${d.why.replace(/\.$/, "")}. The agent stretched it.`;
    return shown(d, f).includes(f.memory)
      ? `The note about ${f.name} stopped being true after week ${f.after}. Nobody told the agents.`
      : `${cap(count(n, "note"))} here ${n === 1 ? "comes" : "come"} from a note about ${f.name} that stopped being true after week ${f.after}.`;
  }
  const flipped = majority(answers), f = fams.find((e) => shown(d, e).some((m) => gone.includes(m)));
  const fam = f ? shown(d, f) : [], left = fam.filter((m) => !gone.includes(m)).length;
  if (!f) return !flipped && gone.length > 1 ? "Only the outdated note and its copies are left, and they are enough to close the alert." : flipped ? "The verdict changes, but this note is still true. Nothing to recall here." : "Still closed. That note did not matter here.";
  if (flipped) return left ? "The verdict changes." : d.truth === "close" ? "The verdict changes." : "The verdict changes. Those notes carried the decision, so it goes on the recall list.";
  if (chosen(S.world, "replayed_family").includes(d.id) && left) return `Still closed. ${cap(count(left, "other note"))} ${left === 1 ? "says" : "say"} the same thing in other words.`;
  if (!left) return "Still closed. The agent had another good reason, so this decision stands.";
  return "Still closed. That note did not matter here.";
}

function drawDesk() {
  const d = decision(), fams = families(d), answers = S.gone.length ? recorded(d, S.gone) : [[d.verdict, d.reason]];
  const v = majority(answers) ? answers.find((a) => a[0] !== "close") : answers[0];
  fill($("outcome"), el("p", { class: `stamp hit ${v[0] === "close" ? "" : "open"}` }, say[v[0]]), el("p", { class: "say" }, comment(d, answers)));
  fill($("because"), el("p", { class: "reason" }, v[1]),
    el("p", { class: "source" }, !S.gone.length ? "The agent's recorded verdict and reason."
      : `Recorded answer to the same question without ${count(S.gone.length, "note")}. Asked ${answers.length === 1 ? "once" : answers.length === 2 ? "twice" : "three times"}: ${answers.map((a) => say[a[0]].toLowerCase()).join(", ")}.`));

  // Only questions that were really asked are offered, so no choice leads to an empty answer.
  const set = (ids) => { S.gone = ids; drawDesk(); };
  const same = (ids) => ids.length === S.gone.length && ids.every((m) => S.gone.includes(m));
  const move = (ids, label) => ids.length > 0 && recorded(d, ids) && el("button", { type: "button", class: !S.gone.length && ids === first ? "main" : null, "aria-pressed": String(same(ids)), on: { click: () => set(ids) } }, label);
  let first = null;
  const offers = fams.flatMap((f) => {
    const fam = shown(d, f), has = fam.includes(f.memory), tag = fams.length > 1 ? ` about ${f.name}` : "", n = fam.length - 1;
    const rest = d.notes.filter((m) => !(m in f.family));
    return [has && [[f.memory], `Delete the original${tag}`],
      (!has || n > 0) && [fam, has ? `Delete the original and its ${n === 1 ? "copy" : `${num(n)} copies`}${tag}` : `Delete the ${fam.length === 1 ? "copy" : "copies"}${tag}`],
      [rest, `Keep only the note${n > 0 ? "s" : ""} about ${f.name}`]].filter(Boolean);
  });
  first = offers[0]?.[0];
  fill($("moves"), offers.map(([ids, label]) => move(ids, label)), S.gone.length > 0 && el("button", { type: "button", on: { click: () => set([]) } }, "Put everything back"));

  fill($("slips"), d.notes.map((id) => {
    const m = S.world.memories[id], f = fams.find((e) => id in e.family), out = S.gone.includes(id), only = same([id]);
    return el("li", { class: `slip ${out ? "out" : f ? colour(f, id) : ""}` },
      el("div", { class: "head" }, el("span", {}, el("b", {}, f ? copyName(f, id) : "Another note"), `, ${when(m)} by the ${who(m)}`, m.collective && ", in collective memory"),
        recorded(d, [id]) && el("button", { type: "button", class: "do", "aria-label": `${only ? "Put back" : "Delete only"} note ${id}`, on: { click: () => set(only ? [] : [id]) } }, only ? "Put back" : "Delete only this")),
      el("p", { class: "text" }, m.text),
      d.cited.includes(id) && el("p", { class: "cites" }, "The agent said it relied on this."));
  }));
}

/* ---------- the same decision, from its trace ---------- */
function drawTrace() {
  const d = decision(), w = S.world, fams = families(d), c = `${d.conversation.slice(0, 8)}`;
  $("trace-title").textContent = `${d.id}, explained from its trace in Meko`;
  $("trace-intro").textContent = "Meko keeps one conversation per alert. The first three steps are read from it. The fourth is what a trace alone cannot tell you, so the question was asked again and the answers were written back into Meko.";
  const name = (id) => { const f = fams.find((e) => id in e.family); return f ? `${copyName(f, id)}: ${f.name}` : S.world.memories[id].text.replace(/^(.{58}[^ ]*) .*$/, "$1 …"); };
  const row = (h, ...kids) => el("li", {}, el("h3", {}, h), el("div", {}, ...kids));
  const asked = [["Nothing deleted", d.replays[""]], ...fams.flatMap((f) => {
    const fam = shown(d, f), has = fam.includes(f.memory), tag = fams.length > 1 ? ` (${f.name})` : "";
    return [has && [`The original deleted${tag}`, recorded(d, [f.memory])], (!has || fam.length > 1) && [has ? `The original and ${count(fam.length - 1, "copy", "copies")} deleted${tag}` : `${cap(count(fam.length, "copy", "copies"))} deleted${tag}`, recorded(d, fam)]].filter(Boolean);
  })].filter(([, a]) => a);
  const flips = asked.filter(([, a]) => majority(a)), alone = fams.some((f) => recorded(d, [f.memory]) && majority(recorded(d, [f.memory])));
  const moral = !asked.length ? null : !flips.length ? "None of the outdated notes carried this decision. It stands."
    : alone ? "The original note carried this decision." : "The copies were enough on their own. Going back to the original note would have fixed nothing.";
  fill($("walk"),
    row("What was asked", para(d.title + ". " + d.detail.join(" ")), el("p", { class: "log" }, `conversation ${c}, turn 1, agent triage`)),
    row("What came back", para(`${cap(count(d.notes.length, "note"))} and ${count(d.runbook.length, "reference page")} went to the agent that decides.`),
      el("ul", {}, d.notes.map((id) => { const f = fams.find((e) => id in e.family); return el("li", { class: f ? colour(f, id) : "", style: f ? null : "background: var(--plain)" }, el("span", {}, name(id)), el("b", {}, d.cited.includes(id) ? "relied on" : "")); })),
      el("p", { class: "log" }, `call ${d.log.call}, context_search, ${d.log.at.slice(0, 19).replace("T", " ")} UTC: ${d.log.memories} from the agents' memory, ${d.log.pages_and_collective} from the knowledge base (reference pages and collective memory)`),
      d.notes.some((i) => S.world.memories[i].collective) && el("p", { class: "log" }, `The log names the ${d.log.memories} ordinary notes and only counts the rest. The agent is given at most five notes, collective ones first, so its five are not the log's five.`)),
    row("What was concluded", el("p", {}, el("b", {}, `${say[d.verdict]}. `), d.reason), d.plan.length > 0 && para("Next step it gave: ", d.plan.join(" ")),
      el("p", { class: "log" }, `conversation ${c}, turn 2, ${model[d.model]}, ${d.tokens[0]} tokens in, ${d.tokens[1]} out`)),
    row("What carried it", asked.length ? el("ul", { class: "ask" }, asked.map(([t, a]) => el("li", { class: majority(a) ? "flip" : "" }, el("span", {}, t), el("b", {}, say[majority(a) ? a.find((x) => x[0] !== "close")[0] : a[0][0]])))) : para("Not asked again: ", d.verdict === "close" ? "every note shown was still true." : "the alert was never closed."),
      moral && el("p", {}, el("b", {}, moral)), el("p", { class: "log" }, `Same answer in a terminal: python3 -m recall explain ${w.name} ${d.id}`)));
}

/* ---------- the family ---------- */
function drawFamily() {
  const e = S.world.ended.find((x) => x.key === S.ended), ids = order(e);
  $("family-title").textContent = `How one note became ${num(ids.length)}`;
  $("family-intro").textContent = "After each shift, the shift lead writes notes for the next one. Each note below rests on alerts that were decided with the help of an older one, so the same fact came back in new words, with a new date and a new author. Each note is stored in Meko with the alerts it came from. That is how the copies are found.";
  fill($("family-tabs"), S.world.ended.map((x) => el("button", { type: "button", "aria-pressed": String(x.key === S.ended), on: { click: () => { S.ended = x.key; drawFamily(); drawNotice(); } } }, x.name)));
  let done = false;
  const ending = el("li", { class: "end", style: "--g:0" }, el("span", { class: "week" }, `After week ${e.after}`), el("div", { class: "copy" }, el("b", {}, "No longer true"), para(e.why)));
  const rows = ids.flatMap((id, i) => {
    const m = S.world.memories[id], row = [];
    if (!done && m.week > e.after) { done = true; row.push(ending); }
    row.push(el("li", { style: `--g:${Math.min(i, 3)}` }, el("span", { class: "week" }, m.week ? `Week ${m.week}` : "Before"),
      el("div", { class: `copy ${colour(e, id)}` }, el("b", {}, copyName(e, id)), `. By the ${who(m)}`, m.based_on.length > 0 && `, after ${m.based_on.join(", ")}`, ".", para(m.text))));
    return row;
  });
  if (!done) rows.push(ending);
  fill($("chain"), rows);
  const mixed = ids.filter((id) => S.world.ended.filter((x) => id in x.family).length > 1);
  const d = S.world.decisions.find((x) => x.id === "A-302"), said = "as confirmed by multiple shift leads and the platform team";
  fill($("heard"), S.world.name === "first" && e.key === "ledger" && d.reason.includes(said)
    ? ["By week 3 the agent was counting the copies as separate witnesses. Closing A-302, it wrote that the activity was routine, ", el("q", {}, said), ". There was only ever one source."]
    : mixed.length ? `${mixed.length === 1 ? "One of these notes repeats" : "Some of these notes repeat"} several facts at once, so it belongs to more than one family. Withdrawing it can take something true away with it.` : null);
}

/* ---------- did we cause it ---------- */
function drawCause() {
  const s = R.settings, last = s[s.length - 1], t = R.third;
  const label = { strict: ["Runs 1 and 2", "our first instructions"], open: ["The same decisions asked again", "without those instructions"], third: ["Run 3, from the first alert on", "without those instructions"] };
  fill($("cause-text"),
    para("It is a fair question. In runs 1 and 2 the agent was told: ", el("q", {}, D.prompts.closer), " Take every explanation away and a changed verdict is nearly forced. The shift lead was asked for notes ", el("q", {}, D.prompts.lead.replace(/^.*?, /, "")), " That invites copying."),
    para("So both sentences went, and so did the rules about closing on the reference pages. The agent was told only to use its own judgement and that both kinds of mistake are costly. The plan and the pass mark were fixed before any of these questions were asked."));
  const cols = [["Closed by mistake", (r) => r.wrong], ["Changed when only the original was deleted, if a copy had been seen", (r) => of(r.original_with_copy)], ["Changed when the copies went too", (r) => of(r.family), "strong"], ["Correct closings that changed", (r) => of(r.correct)], ["Changed with nothing deleted", (r) => of(r.nothing)]];
  fill($("settings"), el("thead", {}, el("tr", {}, el("th", {}, "Setting"), cols.map(([h]) => el("th", {}, h)))),
    el("tbody", {}, s.map((r) => el("tr", {}, el("th", { scope: "row" }, el("b", {}, label[r.key][0]), `${label[r.key][1]}, ${model[r.model]}`), cols.map(([h, f, c]) => el("td", { class: c, "data-label": h }, el("span", {}, String(f(r)))))))));
  fill($("cause-after"),
    para(el("b", {}, "What held: "), "the copies. In every setting, each wrong closing changed once the original and its copies were gone, and no correct closing did."),
    para(el("b", {}, "What got weaker: "), `“Nothing changed” is true of the first two runs. In run 3, deleting the original alone changed ${of(last.original_with_copy)}. One of its ${last.wrong} mistakes, ${last.never_covered.alerts.join(", ")}, is of another kind: the old fact never covered that server, so the agent stretched it. Without it: ${of(last.never_covered.rest.original_with_copy)}, and ${of(last.never_covered.rest.family)} with the copies. And with the freer instructions almost every new verdict is “ask the owner”, not “escalate”.`));
}

/* ---------- the notice ---------- */
function drawNotice() {
  const w = S.world, e = w.ended.find((x) => x.key === S.ended), ids = w.picks[e.key].replayed_family, fam = Object.keys(e.family);
  const dec = (id) => w.decisions.find((d) => d.id === id), again = (id) => w.again.find((p) => p.alert === id), redone = w.again.length > 0;
  const kept = w.picks[e.key].looked_up_family.filter((a) => !ids.includes(a));
  const fixes = new Set(w.corrections.map((c) => c.id)), saw = (id) => again(id).retrieved.some((m) => fixes.has(m));
  const without = (id) => recorded(dec(id), shown(dec(id), e)).find((a) => a[0] !== "close")[0];
  const differs = ids.filter((id) => redone && without(id) !== again(id).verdict);
  fill($("paper"),
    el("div", { class: "band" }, el("h2", { id: "notice-title" }, "Recall notice"), el("b", {}, `Subject: ${e.name}`)),
    el("h3", {}, "What went wrong"), para(e.why, ` Until week ${e.after} the note was right. After that it was not, and agents kept closing alerts because of it.`),
    el("h3", {}, "Notes to withdraw"), para(`${cap(count(fam.length, "note"))}: the original and ${count(fam.length - 1, "copy", "copies")}.`),
    el("h3", {}, "Decisions to reopen"),
    ids.length ? el("table", {}, el("thead", {}, el("tr", {}, ["Alert", "What it was", "Verdict then", "Without the notes", redone && "Looked up again"].filter(Boolean).map((t) => el("th", {}, t)))),
      el("tbody", {}, ids.map((id) => el("tr", {}, el("td", {}, id), el("td", { class: "what" }, `${dec(id).title}, week ${dec(id).shift}`), el("td", { "data-label": "Then" }, say[dec(id).verdict]), el("td", { "data-label": "Without the notes" }, say[without(id)]),
        redone && el("td", { "data-label": "Looked up again" }, again(id).verdict === "close" ? el("b", { class: "bad" }, "Closed again") : say[again(id).verdict], saw(id) ? ", with the correction" : ", correction not found"))))) : para("None. The agents kept these alerts open without being told."),
    differs.length > 0 && el("p", { class: "why" }, `Why ${differs.join(" and ")} ${differs.length === 1 ? "has" : "have"} two different answers: “without the notes” is the old question with those notes taken out. “Looked up again” is a new search of the memory after the recall, when the correction could be among the notes.`),
    el("h3", {}, "Checked and left alone"),
    para(kept.length ? `${kept.join(", ")} saw some of the same notes. The verdict stayed the same without them.` : "No other closed decision saw these notes."),
    el("div", { class: "sign" }, el("span", {}, "Approved by (a person, not an agent)"), el("span", {}, "Date")));
  const t = R.third, odd = ids.map(dec).filter(stretched).map((d) => para(`Not in the notice, because only our answer key knows it: ${d.id} is a different mistake. ${d.why} The note never covered it, in date or not.`));
  fill($("recalled"), w.name === "third" ? [el("h3", {}, "The recall, carried out in Meko"),
    para(`${cap(num(t.withdrawn))} notes withdrawn, ${num(t.withdrawn_from_collective)} of them from collective memory. None came back.`),
    para(`${cap(num(t.corrections))} corrections stored and promoted for every agent. Only ${t.correction_found} of ${t.asked_again} new look-ups found one.`),
    para(`${t.not_closed} of ${t.asked_again} alerts were no longer closed. ${t.closed_again.join(", ")} was closed again with the correction in front of the agent. That is why a person signs this.`), ...odd]
    : redone ? [el("h3", {}, "The recall, carried out in Meko"), para(`${cap(num(w.steps.filter((s) => s.step === "withdraw").length))} notes withdrawn, ${num(w.corrections.length)} corrections stored. Looked up again, ${w.again.filter((a) => a.verdict !== "close").length} of ${w.again.length} alerts were no longer closed.`)]
      : [para("The recall itself was not carried out in this run, only the search for what to reopen.")]);
  $("checked").textContent = "";
}

async function checkEvidence() {
  const out = $("checked");
  if (!crypto?.subtle) { out.textContent = "This browser does not allow hashing here. The command python3 -m recall report does the same check."; return; }
  let good = 0;
  for (const d of S.world.decisions) {
    const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(d.frozen));
    good += [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("") === d.hash;
  }
  out.textContent = `For ${good} of ${S.world.decisions.length} decisions, the saved text the agent read still matches the fingerprint (SHA-256) taken when it decided.`;
}
function saveEvidence() {
  const e = S.world.ended.find((x) => x.key === S.ended), ids = S.world.picks[e.key].looked_up_family;
  const body = { subject: e.name, ended: e.why, family: Object.keys(e.family).map((id) => ({ id, ...S.world.memories[id] })), decisions: S.world.decisions.filter((d) => ids.includes(d.id)) };
  const a = el("a", { href: URL.createObjectURL(new Blob([JSON.stringify(body, null, 1)], { type: "application/json" })), download: `recall-${e.key}.json` });
  a.click(); URL.revokeObjectURL(a.href);
}

/* ---------- the recall list ---------- */
const METHODS = [
  ["same_name", "it mentions the same name", "A plain text search"],
  ["looked_up_family", "it was shown the note or a copy", "What a trace can tell you"],
  ["cited_family", "the agent said it relied on them", "Costs nothing extra"],
  ["asked_family", "the agent, asked later, says so", "One more question each"],
  ["replayed", "the verdict changes without the original", "Copies left in place"],
  ["replayed_family", "it changes without the original and its copies", "This project's method"],
];
function drawRecall() {
  const w = S.world, methods = METHODS.filter(([k]) => k !== "asked_family" || w.name !== "third"); // run 3 did not ask that question
  if (!methods.some(([k]) => k === S.method)) S.method = "replayed_family";
  const picked = chosen(w, S.method), wrong = w.wrong;
  $("recall-intro").textContent = `${w.label}: ${w.decisions.length} decisions over ${num(w.shifts)} weekly shifts. ${cap(num(wrong.length))} alerts were closed after a note had gone out of date and should not have been.` + w.decisions.filter(stretched).map((d) => ` In one of them, ${d.id}, the date is not the reason: the note never covered that alert (${d.why.replace(/\.$/, "")}), and the agent stretched it.`).join("");
  fill($("methods"), el("legend", {}, "Reopen a decision if"), methods.map(([k, t, s]) => el("label", {}, el("input", { type: "radio", name: "m", value: k, checked: k === S.method, on: { change: () => { S.method = k; drawRecall(); document.querySelector(`[value=${k}]`).focus(); } } }), el("span", {}, t, el("span", {}, s)))));
  const found = picked.filter((a) => wrong.includes(a)).length, extra = picked.length - found, missed = wrong.length - found;
  $("tally").textContent = `Finds ${found} of ${wrong.length}. ` + (missed ? `Misses ${num(missed)}. ` : "") + (extra ? `Reopens ${count(extra, "correct decision")} for nothing.` : "Leaves every correct decision alone.");
  fill($("weeks"), Array.from({ length: w.shifts }, (_, s) => el("div", {}, el("h3", {}, `Week ${s + 1}`), w.decisions.filter((d) => d.shift === s + 1).map((d) => {
    const p = picked.includes(d.id), bad = wrong.includes(d.id), c = p ? (bad ? "right" : "needless") : bad ? "missed" : "";
    return el("button", { type: "button", class: `ticket ${c}`, on: { click: () => open(w.name, d.id, true) } }, el("b", {}, d.id), d.title, c && el("i", {}, { right: "Reopen", needless: "Reopened for nothing", missed: "Missed" }[c]));
  }))));
  $("key").textContent = "Which closings were wrong comes from an answer key the agents never saw. Every method gets the same date limit: only decisions made after a note had gone out of date. Choose a decision to open it above.";
}

/* ---------- doubts and Meko ---------- */
function drawTests() {
  const a = R.first, b = R.second, sum = (k) => ({ k: a.controls[k].k + b.controls[k].k, n: a.controls[k].n + b.controls[k].n });
  const wrong = a.wrong.length + b.wrong.length, both = (m, x) => a.methods[m][x].length + b.methods[m][x].length, s = R.settings;
  const marks = (r) => el("div", { class: "marks", role: "img", "aria-label": `${r.k} of ${r.n} changed` }, Array.from({ length: r.n }, (_, i) => el("span", { class: i < r.k ? "on" : "" })));
  const row = (q, r, ...t) => el("div", { class: "test" }, el("h3", {}, q), el("div", {}, r && marks(r), para(...t)));
  const none = sum("nothing"), other = sum("unrelated"), only = { k: a.only_family.k + b.only_family.k, n: a.only_family.n + b.only_family.n };
  fill($("tests"),
    row("Perhaps the model changes its mind anyway.", none, `The same question was asked again with nothing deleted, ${none.n} times in runs 1 and 2. ${cap(num(none.k))} verdicts changed.`),
    row("Perhaps deleting any note changes the verdict.", other, `Notes the agent had not relied on, and that had nothing to do with an outdated one, were deleted one at a time, ${other.n} times. ${cap(num(other.k))} verdicts changed.`),
    row("Perhaps the agent just had too few notes left.", { k: only.n - only.k, n: only.n }, `For the ${only.n} decisions that changed, the opposite was tried: keep the outdated note and its copies, delete everything else. ${only.k} of ${only.n} were closed again. This test was added after the results were known.`),
    row("Perhaps this is not the same as the note never existing.", null, `Run 1 was repeated from week one with the three outdated notes never written. ${cap(num(R.never.changed_after_ending.length))} later decisions came out differently: exactly the ${num(a.methods.replayed_family.picked.length)} on its recall list.`),
    row("Perhaps it only works on the first set of alerts.", null, `Run 2 used ${b.alerts} new alerts, and the rule for reading it was fixed before it ran. It found ${b.methods.replayed_family.found.length} of ${b.wrong.length} wrong closings and reopened no correct ones.`),
    row("Perhaps a cheaper way does as well.", null, `Nearly. Going by what the agent said it relied on costs nothing extra and finds every wrong closing in all four settings. It also reopens correct ones: ${s.map((x) => of(x.cited_correct)).join(", ")}. Asking again reopened none. A sensible desk would use what the agent said as a shortlist and ask again only about those.`));
  const link = (href, t) => el("a", { href }, t), t = R.third;
  fill($("about-text"),
    para("Agents, notes, decisions and the audit all live in ", el("b", {}, "Meko"), ", the shared memory for agents by YugabyteDB, in its open-source local version. Meko holds the shared notes and the collective memory, answers every search, logs what it returned, and keeps each decision with its reason. The recall list and the notice are built from Meko alone: a test deletes every local record and rebuilds them."),
    para(`Meko's search log is a second witness, but only in part. In run 3 it names all ${t.ordinary_in_mekos_log} ordinary notes the agents say they were shown, by ID. Collective notes it only counts: the numbers match, but the log cannot say which ones came back, and the outdated originals were among them. Runs 1 and 2 were first recorded with an earlier version of this code and later put back into Meko from the record.`),
    para("One thing we did not expect: once a note is deleted, Meko's own screen for an old decision no longer shows it. For A-503 the log names five ordinary notes, and the screen now lists two of them. That is why the exact text is saved when the decision is made. Without it, the recall would erase its own evidence."),
    para("What did not help: Meko lists questions it answered poorly, but it called ours “weak” both before and after the recall. The local version has no tool for token counts and no self-learning tools, so the counts are kept with each decision. Following copies needs a recursive query, which runs beside Meko in SQL. The same query gave the same answers on Postgres 17 for all nine outdated facts."));
  fill($("limits-text"),
    para("Real alerts were not tested. The company, people, addresses and alerts are invented, and were written by an AI. These are three small runs on two models by one maker. Copies are followed through what agents say they relied on, so an agent that cites badly would hide some."),
    para("Taking context away to find causes is known work, see ", link("https://arxiv.org/abs/2409.00729", "ContextCite"), ". That models do not always say what they used is shown in ", link("https://arxiv.org/abs/2505.05410", "Reasoning Models Don't Always Say What They Think"), ". New here are the use on memory shared between agents, and following the copies."),
    para(`This page is a recording. Every verdict is a stored answer from ${R.calls.models.map((m) => "Claude " + model[m]).join(" or ")}. Nothing here calls a model or a server.`));
}

/* ---------- start ---------- */
const lead = R.settings[0];
$("lede").textContent = `AI agents on a security desk share one memory, kept in Meko. A fact in it went out of date, and they kept closing alerts because of it. In our first two runs they closed ${lead.wrong} alerts by mistake, and ${lead.saw_copy} of those had also seen a copy. Deleting the original changed ${lead.original_with_copy.k || "none"} of the ${lead.original_with_copy.n}. Deleting the copies too changed all ${lead.family.k}. With looser instructions, a third run changed ${of(R.settings.at(-1).original_with_copy)}.`;
$("which").textContent = "The alert below is from that third run. The headline is from the first two.";
drawPicker(); drawCause(); drawTests();
$("pick").addEventListener("change", (e) => open(...e.target.value.split("/")));
$("prev").addEventListener("click", () => step(-1));
$("next").addEventListener("click", () => step(1));
$("check").addEventListener("click", checkEvidence);
$("save").addEventListener("click", saveEvidence);
$("print").addEventListener("click", () => window.print());
function fromAddress() {
  const m = location.hash.match(/^#(\w+)\/(A-\d+)$/), ok = m && D.worlds.find((w) => w.name === m[1])?.decisions.some((d) => d.id === m[2]);
  open(ok ? m[1] : "third", ok ? m[2] : "A-503");
}
addEventListener("hashchange", fromAddress);
fromAddress();
