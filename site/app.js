"use strict";
// Everything shown is read from data.js, which python3 -m recall report writes from the raw records.
const D = window.RECALL, R = D.results;
const $ = (id) => document.getElementById(id);
const say = { close: "Closed", ask_owner: "Ask the owner", escalate: "Escalate" };
const small = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];
const num = (n) => small[n] ?? String(n);
const cap = (s) => s[0].toUpperCase() + s.slice(1);
const count = (n, one, many) => `${num(n)} ${n === 1 ? one : many || one + "s"}`;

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

const S = { world: D.worlds[0], id: null, gone: new Set(), ended: null, method: "replayed_family" };
const decision = () => S.world.decisions.find((d) => d.id === S.id);
const families = (d) => S.world.ended.filter((e) => d.shift > e.after && d.notes.some((m) => m in e.family)).sort((a, b) => shown(d, b).length - shown(d, a).length);
const shown = (d, e) => d.notes.filter((m) => m in e.family);

// How many hand-overs lie between a note and the first one it descends from: the longest way, so a copy of a copy counts as two.
function generation(e, id) {
  if (id === e.memory) return 0;
  const up = S.world.memories[id].parents.filter((p) => p in e.family && p !== id);
  return 1 + Math.max(0, ...up.map((p) => generation(e, p)));
}
const copyName = (g) => ["The original", "A copy", "A copy of a copy", "A third-hand copy"][Math.min(g, 3)];
const majority = (answers) => answers.filter((a) => a[0] !== "close").length * 2 > answers.length;

/* ---------- one decision ---------- */
function drawPicker() {
  fill($("pick"), D.worlds.map((w, i) => el("optgroup", { label: i ? "Second world" : "First world" },
    w.decisions.map((d) => el("option", { value: `${i}/${d.id}` }, `${d.id}  ${d.title}`)))));
}

function open(world, id, scroll) {
  const changed = S.world !== D.worlds[world];
  S.world = D.worlds[world]; S.id = id; S.gone = new Set();
  $("pick").value = `${world}/${id}`;
  const f = families(decision())[0];
  if (changed || !S.ended) S.ended = (f || S.world.ended[0]).key;
  if (f && !shown(decision(), S.world.ended.find((e) => e.key === S.ended)).length) S.ended = f.key;
  drawSheet(); drawDesk(); drawFamily(); drawRecall(); drawNotice();
  history.replaceState(null, "", `#${world + 1}/${id}`);
  if (scroll) $("desk").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}

function step(by) {
  const all = D.worlds.flatMap((w, i) => w.decisions.map((d) => [i, d.id]));
  const at = all.findIndex(([i, id]) => D.worlds[i] === S.world && id === S.id);
  open(...all[(at + by + all.length) % all.length]);
}

function drawSheet() {
  const d = decision();
  fill($("sheet"),
    el("p", { class: "no" }, `ALERT ${d.id}, WEEK ${d.shift}`), el("h2", {}, d.title),
    el("div", { class: "detail" }, d.detail.map((t) => el("p", {}, t))),
    el("details", {}, el("summary", {}, "Runbook page the agent was shown"), d.runbook.map((t) => el("p", {}, t.replace(/^Document:.*\nSection:.*\n+/, "")))));
}

function answerFor(d) {
  if (!S.gone.size) return [[d.verdict, d.reason]];
  return d.replays[[...S.gone].sort().join("+")];
}

function comment(d, answers) {
  const fams = families(d), gone = S.gone;
  if (!Object.keys(d.replays).length) {
    return d.verdict === "close" ? "This decision was not replayed: none of the notes shown had ended by then." : "This alert was not closed, so there is nothing to reopen.";
  }
  if (!gone.size) {
    const f = fams[0], rest = shown(d, f).length;
    return shown(d, f).includes(f.memory)
      ? `The note about ${f.name} had stopped being true after week ${f.after}. Nobody told the agents. Take it away.`
      : `${cap(count(rest, "note"))} here ${rest === 1 ? "goes" : "go"} back to a note about ${f.name} that ended after week ${f.after}.`;
  }
  if (!answers) return "This combination was not asked, so there is no answer to show. Each note alone and each whole family were.";
  const open = majority(answers), f = fams.find((e) => shown(d, e).some((m) => gone.has(m)));
  const fam = f ? shown(d, f) : [], left = fam.filter((m) => !gone.has(m)).length;
  if (gone.size === d.notes.length - fam.length && fam.every((m) => !gone.has(m))) return "Only the ended note and its copies are left, and they are enough to close the alert.";
  if (open && f && !left) return d.truth === "close" ? "The verdict changes." : "The verdict changes. Those notes carried the decision, so it goes on the recall list.";
  if (open) return f ? "The verdict changes." : "The verdict changes, but this note is still true. Nothing to recall here.";
  const carried = f && S.world.picks[f.key].replayed_family.includes(d.id), other = chosen(S.world, "replayed_family").includes(d.id);
  if (f && !carried && other) return "Still closed. What carried this decision is among the other notes.";
  if (carried && left && gone.has(f.memory)) return `Still closed. ${cap(count(left, "later note"))} ${left === 1 ? "says" : "say"} the same thing in other words.`;
  if (f && !left) return "Still closed. The agent had another good reason, so this decision stands.";
  return "Still closed. That note did not matter here.";
}

function drawDesk() {
  const d = decision(), fams = families(d), can = Object.keys(d.replays).length > 0, answers = answerFor(d);
  const v = answers && (majority(answers) ? answers.find((a) => a[0] !== "close") : answers[0]);
  const wide = $("outcome").classList.contains("wide");
  fill($("outcome"),
    el("p", { class: `stamp hit ${!v ? "none" : v[0] === "close" ? "" : "open"}` }, v ? say[v[0]] : "Not asked"),
    el("p", { class: "say" }, comment(d, answers)),
    v && el("p", { class: "reason" }, v[1]),
    v && el("p", { class: "source" }, !S.gone.size ? "The agent's recorded verdict and reason."
      : `Recorded answer to the same question without ${count(S.gone.size, "note")}. Asked ${answers.length === 1 ? "once" : answers.length === 2 ? "twice" : "three times"}: ${answers.map((a) => say[a[0]].toLowerCase()).join(", ")}.`),
    v && el("button", { type: "button", class: "more", on: { click: () => { $("outcome").classList.toggle("wide"); drawDesk(); } } }, wide ? "Hide the reason" : "Read the reason"));

  const set = (ids) => { S.gone = new Set(ids); drawDesk(); };
  const same = (ids) => ids.length === S.gone.size && ids.every((m) => S.gone.has(m));
  fill($("moves"), can && fams.flatMap((f) => {
    const fam = shown(d, f), has = fam.includes(f.memory), tag = fams.length > 1 ? ` about ${f.name}` : "";
    return [has && el("button", { type: "button", "aria-pressed": String(same([f.memory])), on: { click: () => set([f.memory]) } }, `Take away the ended note${tag}`),
      (fam.length > 1 || !has) && el("button", { type: "button", "aria-pressed": String(same(fam)), on: { click: () => set(fam) } }, has ? `Take away its ${fam.length === 2 ? "copy" : "copies"} too${tag && `, ${f.name}`}` : `Take away the ${fam.length === 1 ? "copy" : "copies"}${tag}`)];
  }), can && el("button", { type: "button", disabled: !S.gone.size, on: { click: () => set([]) } }, "Put everything back"));

  const focus = document.activeElement?.dataset?.note;
  fill($("slips"), d.notes.map((id) => {
    const m = S.world.memories[id], f = fams.find((e) => id in e.family), g = f ? generation(f, id) : null, out = S.gone.has(id);
    return el("li", {}, el("button", {
      type: "button", class: `slip ${f ? "g" + Math.min(g, 3) : ""}`, "data-note": id, "aria-pressed": can ? String(out) : null, disabled: !can,
      on: { click: () => { const s = new Set(S.gone); s.has(id) ? s.delete(id) : s.add(id); set([...s]); } },
    }, el("span", { class: "head" }, el("span", {}, el("b", {}, f ? copyName(g) + (g ? "" : ", ended") : "Another note"), ` week ${m.week}, ${m.by.replace(/, shift \d+$/, "")}`),
      can && el("span", { class: "do" }, out ? "Put back" : "Take away")),
    el("span", { class: "text" }, m.text),
    d.cited.includes(id) && el("span", { class: "cites" }, "The agent said it relied on this.")));
  }));
  if (focus) document.querySelector(`[data-note="${focus}"]`)?.focus();
}

/* ---------- the family ---------- */
function drawFamily() {
  const e = S.world.ended.find((x) => x.key === S.ended), ids = Object.keys(e.family);
  const order = ids.sort((a, b) => S.world.memories[a].week - S.world.memories[b].week || generation(e, a) - generation(e, b));
  $("family-title").textContent = `How one note became ${num(ids.length)}`;
  $("family-intro").textContent = "After each shift, the shift lead writes notes for the next one. Nobody set out to copy anything. But each note below was based on alerts decided with the help of an older one, so the old fact came back in new words, under a new name and a new date.";
  fill($("family-tabs"), S.world.ended.map((x) => el("button", { type: "button", "aria-pressed": String(x.key === S.ended), on: { click: () => { S.ended = x.key; drawFamily(); drawNotice(); } } }, x.name)));
  let done = false;
  const rows = order.flatMap((id) => {
    const m = S.world.memories[id], g = generation(e, id), row = [];
    if (!done && m.week > e.after) { done = true; row.push(ending(e)); }
    row.push(el("li", { style: `--g:${g}` }, el("span", { class: "week" }, `Week ${m.week}`),
      el("div", { class: `copy g${Math.min(g, 3)}` }, el("b", {}, copyName(g)), ` by ${m.by.replace(/, shift \d+$/, "")}`, m.based_on.length > 0 && `, after ${m.based_on.join(" and ")}`, el("p", {}, m.text))));
    return row;
  });
  if (!done) rows.push(ending(e));
  fill($("chain"), rows);
  const d = S.world.decisions.find((x) => x.id === "A-302"), said = "as confirmed by multiple shift leads and the platform team";
  const heard = S.world === D.worlds[0] && e.key === "ledger" && d.reason.includes(said);
  fill($("heard"), heard && ["By week 3 the agent was counting the copies as separate witnesses. Closing A-302, it wrote that the activity was routine, ", el("q", {}, said), ". There was only ever one source."]);
}
const ending = (e) => el("li", { class: "end", style: "--g:0" }, el("span", { class: "week" }, `Week ${e.after + 1}`), el("div", { class: "copy" }, el("b", {}, "No longer true"), el("p", {}, e.why)));

/* ---------- the recall list ---------- */
const METHODS = [
  ["same_name", "it mentions the same name", "A plain text search"],
  ["looked_up_family", "it was shown the note or a copy", "What a trace can tell you"],
  ["cited_family", "the agent said it relied on them", "Costs nothing extra"],
  ["asked_family", "the agent, asked later, says so", "One more question each"],
  ["replayed", "the verdict changes without the note", "Copies left in place"],
  ["replayed_family", "it changes without the note and its copies", "This project's method"],
];
const chosen = (w, m) => [...new Set(Object.values(w.picks).flatMap((p) => p[m]))].sort();
const wrongOf = (w) => (w === D.worlds[0] ? R.first : R.second).wrong;

function drawRecall() {
  const w = S.world, picked = chosen(w, S.method), wrong = wrongOf(w), i = D.worlds.indexOf(w);
  $("recall-intro").textContent = `${w.decisions.length} decisions over ${num(w.shifts)} weekly shifts. ${cap(num(wrong.length))} alerts were closed after a note had ended and should not have been. The agents never knew. Choose a way to look for them.`;
  const box = $("methods");
  if (box.children.length === 1) {
    box.append(...METHODS.map(([k, t, s]) => el("label", {}, el("input", { type: "radio", name: "m", value: k, checked: k === S.method, on: { change: () => { S.method = k; drawRecall(); } } }), el("span", {}, t, el("span", {}, s)))));
  }
  const found = picked.filter((a) => wrong.includes(a)).length, extra = picked.length - found, missed = wrong.length - found;
  $("tally").textContent = `Finds ${found} of ${wrong.length}. ` + (missed ? `Misses ${num(missed)}. ` : "") + (extra ? `Reopens ${count(extra, "correct decision")} for nothing.` : "Leaves every correct decision alone.");
  fill($("weeks"), Array.from({ length: w.shifts }, (_, s) => el("div", {}, el("h3", {}, `Week ${s + 1}`), w.decisions.filter((d) => d.shift === s + 1).map((d) => {
    const p = picked.includes(d.id), bad = wrong.includes(d.id), c = p ? (bad ? "right" : "needless") : bad ? "missed" : "";
    return el("button", { type: "button", class: `ticket ${c}`, on: { click: () => open(i, d.id, true) } }, el("b", {}, d.id), d.title, c && el("i", {}, { right: "Reopen", needless: "Reopened for nothing", missed: "Missed" }[c]));
  }))));
  $("key").textContent = "Which closings were wrong comes from an answer key the agents never saw. Every method gets the same date limit: only decisions made after a note had ended. Choose a decision to open it above.";
}

/* ---------- the notice ---------- */
function drawNotice() {
  const w = S.world, e = w.ended.find((x) => x.key === S.ended), ids = w.picks[e.key].replayed_family, fam = Object.keys(e.family);
  const fix = w.repair, prop = (id) => fix?.proposals.find((p) => p.alert === id), dec = (id) => w.decisions.find((d) => d.id === id);
  const kept = w.picks[e.key].looked_up_family.filter((a) => !ids.includes(a));
  fill($("paper"),
    el("div", { class: "band" }, el("h2", { id: "notice-title" }, "Recall notice"), el("b", {}, `Subject: ${e.name}`)),
    el("h3", {}, "What went wrong"), el("p", {}, e.why, ` Until week ${e.after} the note was right. After that it was not, and agents kept closing alerts because of it.`),
    el("h3", {}, "Notes to withdraw"), el("p", {}, `${cap(count(fam.length, "note"))}: the original and ${count(fam.length - 1, "copy", "copies")} written from it.`),
    el("h3", {}, "Decisions to reopen"),
    ids.length ? el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Alert"), el("th", {}, "What it was"), el("th", {}, "Verdict then"), el("th", {}, fix ? "Proposed now" : "Without the notes"))),
      el("tbody", {}, ids.map((id) => {
        const d = dec(id), key = shown(d, e).sort().join("+"), now = prop(id)?.verdict || d.replays[key].find((a) => a[0] !== "close")[0];
        return el("tr", {}, el("td", {}, id), el("td", {}, `${d.title}, week ${d.shift}`), el("td", {}, say[d.verdict]), el("td", {}, say[now]));
      }))) : el("p", {}, "None. The agents kept these alerts open without being told."),
    el("h3", {}, "Checked and left alone"),
    el("p", {}, kept.length ? `${kept.join(", ")} saw the same notes. The verdict stayed the same without them.` : "No other closed decision saw these notes."),
    fix && ids.length > 0 && el("p", { style: "margin-top:.75rem" }, "The proposed verdicts come from asking again after the notes were withdrawn and this correction was stored in shared memory."),
    el("div", { class: "sign" }, el("span", {}, "Approved by (a person, not an agent)"), el("span", {}, "Date")));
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
  out.textContent = `${good} of ${S.world.decisions.length} frozen contexts match the SHA-256 recorded when the decision was made.`;
}
function saveEvidence() {
  const e = S.world.ended.find((x) => x.key === S.ended), ids = S.world.picks[e.key].looked_up_family;
  const body = { subject: e.name, ended: e.why, family: Object.keys(e.family).map((id) => ({ id, ...S.world.memories[id] })), decisions: S.world.decisions.filter((d) => ids.includes(d.id)) };
  const a = el("a", { href: URL.createObjectURL(new Blob([JSON.stringify(body, null, 1)], { type: "application/json" })), download: `recall-${e.key}.json` });
  a.click(); URL.revokeObjectURL(a.href);
}

/* ---------- doubts ---------- */
function drawTests() {
  const a = R.first, b = R.second, sum = (k) => ({ k: a.controls[k].k + b.controls[k].k, n: a.controls[k].n + b.controls[k].n });
  const wrong = a.wrong.length + b.wrong.length, both = (m, x) => a.methods[m][x].length + b.methods[m][x].length;
  const marks = (r) => el("div", { class: "marks", role: "img", "aria-label": `${r.k} of ${r.n} changed` }, Array.from({ length: r.n }, (_, i) => el("span", { class: i < r.k ? "on" : "" })));
  const row = (q, r, t) => el("div", { class: "test" }, el("h3", {}, q), el("div", {}, r && marks(r), el("p", {}, t)));
  const none = sum("nothing"), other = sum("unrelated"), only = { k: a.only_family.k + b.only_family.k, n: a.only_family.n + b.only_family.n };
  fill($("tests"),
    row("Perhaps the model changes its mind anyway.", none, `The same question was asked again with nothing taken away, ${none.n} times. ${cap(num(none.k))} verdicts changed.`),
    row("Perhaps taking away any note changes the verdict.", other, `Notes the agent had not relied on, and that had nothing to do with an ended note, were taken away one at a time, ${other.n} times. ${cap(num(other.k))} verdicts changed.`),
    row("Perhaps the agent just had too few notes left.", { k: only.n - only.k, n: only.n }, `For the ${only.n} decisions that changed, the opposite was tried: keep the ended note and its copies, take away everything else. ${only.k} of ${only.n} were closed again. This test was added after the results were known.`),
    row("Perhaps replaying is not the same as the note never existing.", null, `The first world was run again from week one with the three ended notes never written. ${cap(num(R.never.changed_after_ending.length))} later decisions came out differently: exactly the ${num(a.methods.replayed_family.picked.length)} on the recall list.`),
    row("Perhaps it only works on the first set of alerts.", null, `A second world of ${b.alerts} new alerts was written, and the rule for reading it fixed, before it was run. The recall found ${b.methods.replayed_family.found.length} of ${b.wrong.length} wrong closings there too, and reopened no correct ones.`),
    row("Perhaps a cheaper way does as well.", null, `Nearly. Going by what the agent said it relied on costs nothing extra and also found ${both("cited_family", "found")} of ${wrong} across both worlds. It would have reopened ${num(both("cited_family", "needless"))} correct decisions for nothing. The advantage of replaying rests on those ${num(both("cited_family", "needless"))}, which is a small number. A sensible desk would use citations as the shortlist and replay only those.`));
  const p = (...t) => el("p", {}, ...t);
  const link = (href, t) => el("a", { href }, t);
  fill($("about-text"),
    p("This is a recording. Every verdict and reason here is a stored answer from ", el("b", {}, "Claude Haiku 4.5"), `, and nothing on this page calls a model or a server. The company, people, addresses and alerts are invented.`),
    p("Shared memory, look-ups and frozen contexts ran on ", el("b", {}, "Meko"), `, the open-source version, on one computer. Meko's traces record which notes an agent was shown. They do not say which note changed the answer. That is the gap this project fills.`),
    p("Limits: one small model, two worlds written by an AI for this project, ", `${wrong} wrong closings in all. Copies are traced through the notes agents say they relied on, so an agent that cites badly would hide some.`),
    p("Taking context away to find causes is known work, see ", link("https://arxiv.org/abs/2409.00729", "ContextCite"), ". That models do not always say what they used is shown in ", link("https://arxiv.org/abs/2505.05410", "Reasoning Models Don't Always Say What They Think"), ". New here are the use on memory shared between agents, and following the copies."));
}

/* ---------- start ---------- */
drawPicker(); drawTests();
$("pick").addEventListener("change", (e) => { const [w, id] = e.target.value.split("/"); open(+w, id); });
$("prev").addEventListener("click", () => step(-1));
$("next").addEventListener("click", () => step(1));
$("check").addEventListener("click", checkEvidence);
$("save").addEventListener("click", saveEvidence);
$("print").addEventListener("click", () => window.print());
function fromAddress() {
  const m = location.hash.match(/^#([12])\/(A-\d+)$/);
  const ok = m && D.worlds[m[1] - 1].decisions.some((d) => d.id === m[2]);
  open(ok ? m[1] - 1 : 0, ok ? m[2] : "A-503");
}
addEventListener("hashchange", fromAddress);
fromAddress();
