// The film: real screens of the page and of Meko's own web UI, with captions. No sound.
// Needs: Playwright (PLAYWRIGHT=path), ffmpeg, and a local Meko that holds the third run with its web UI on (MEKO_UI=http://127.0.0.1:7791).
// node video/film.cjs <empty folder for frames>
const fs = require("fs"), path = require("path"), { execFileSync } = require("child_process");
const { chromium } = require(process.env.PLAYWRIGHT || "playwright");
const ROOT = path.resolve(__dirname, ".."), OUT = process.argv[2], UI = process.env.MEKO_UI, ONLY = process.argv[3]?.split(",");
const font = (n) => fs.readFileSync(path.join(ROOT, "site/fonts", n)).toString("base64");
const F4 = font("archivo-narrow-latin-400-normal.woff2"), F7 = font("archivo-narrow-latin-700-normal.woff2");
const FPS = 30, W = 1920, H = 1080, BAR = 156;
const list = []; let n = 0, page, at = [W * 0.62, 500], total = 0, scene = 0;
const captions = [];

async function frame(seconds) {
  const f = path.join(OUT, `f${String(n++).padStart(5, "0")}.jpg`);
  await page.screenshot({ path: f, type: "jpeg", quality: 94 });
  list.push([f, seconds]); total += seconds;
}
async function overlay() {
  await page.evaluate(async ({ F4, F7, BAR }) => {
    for (const [w, d] of [["400", F4], ["700", F7]]) { const f = new FontFace("Film", `url(data:font/woff2;base64,${d})`, { weight: w }); await f.load(); document.fonts.add(f); }
    const mk = (id, css) => { const d = document.createElement("div"); d.id = id; d.style.cssText = css; document.documentElement.append(d); return d; };
    mk("film-bar", `position:fixed;left:0;right:0;bottom:0;height:${BAR}px;background:#192045;color:#fff;font:700 46px/1.18 Film;display:flex;align-items:center;padding:0 90px;z-index:99998;text-wrap:balance;box-sizing:border-box`);
    mk("film-mark", "position:fixed;border:6px solid #b81d13;z-index:99997;display:none;box-sizing:border-box;pointer-events:none");
    mk("film-cur", "position:fixed;width:34px;height:46px;z-index:99999;display:none;pointer-events:none").innerHTML = '<svg viewBox="0 0 17 23" width="34" height="46"><path d="M1 1v17l4.500-4 3 7 3-1.300-3-6.900H15z" fill="#192045" stroke="#fff" stroke-width="1.400"/></svg>';
  }, { F4, F7, BAR });
}
const ease = (t) => t < 0.5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2;
const cursor = (on) => page.evaluate(([on, x, y]) => { const c = document.getElementById("film-cur"); c.style.display = on ? "block" : "none"; c.style.left = x + "px"; c.style.top = y + "px"; }, [on, ...at]);
async function say(text, extra = 0) {
  await page.evaluate((t) => { document.getElementById("film-bar").textContent = t; }, text);
  const s = Math.max(4, text.split(/\s+/).length * 0.33 + 1.3) + extra;
  captions.push([total, total + s, text]); await frame(s);
}
// Change something in the picture while the same caption stays.
async function hold(s) { captions.length && (captions[captions.length - 1][1] = total + s); await frame(s); }
async function mark(sel, pad = 8) {
  await page.evaluate(([sel, pad]) => {
    const m = document.getElementById("film-mark"), e = typeof sel === "string" ? document.querySelector(sel) : null;
    if (!e) { m.style.display = "none"; return; }
    const r = e.getBoundingClientRect(); Object.assign(m.style, { display: "block", left: r.left - pad + "px", top: r.top - pad + "px", width: r.width + 2 * pad + "px", height: r.height + 2 * pad + "px" });
  }, [sel, pad]);
}
async function scrollTo(sel, top = 40, seconds = 1.2) {
  await mark(null);
  const [a, b] = await page.evaluate(([sel, top]) => { const s = document.scrollingElement; const e = typeof sel === "string" ? document.querySelector(sel).getBoundingClientRect().top + s.scrollTop - top : sel; return [s.scrollTop, Math.max(0, Math.min(e, s.scrollHeight - innerHeight))]; }, [sel, top]);
  const k = Math.round(seconds * FPS);
  for (let i = 1; i <= k; i++) { await page.evaluate((y) => window.scrollTo({ top: y, behavior: "instant" }), a + (b - a) * ease(i / k)); await frame(1 / FPS); }
  if (captions.length) captions[captions.length - 1][1] = total;
}
async function click(sel) {
  const h = page.locator(sel).first(), b = await h.boundingBox(), from = [...at], to = [b.x + b.width * 0.6, b.y + b.height * 0.55];
  for (let i = 1; i <= 20; i++) { at = [0, 1].map((k) => from[k] + (to[k] - from[k]) * ease(i / 20)); await cursor(true); await frame(1 / FPS); }
  await frame(0.25); await h.evaluate((e) => e.click()); await page.waitForTimeout(400);
  if (captions.length) captions[captions.length - 1][1] = total;
}
async function site(hash = "", zoom = 1.42) {
  await page.goto("about:blank"); await page.goto("file://" + ROOT + "/site/index.html" + hash); await page.waitForTimeout(300);
  await page.evaluate((z) => { document.body.style.zoom = z; document.body.style.paddingBottom = "300px"; const s = document.createElement("style"); s.textContent = ".stamp.hit{animation:none!important} html{scrollbar-width:none}"; document.head.append(s); }, zoom);
  await overlay();
}
async function meko(p, zoom = 1.45) {
  await page.goto(UI + p); await page.waitForTimeout(2500);
  await page.evaluate((z) => { document.body.style.zoom = z; }, zoom); await overlay();
}
async function card(html) {
  await page.goto("about:blank"); await page.goto("file://" + ROOT + "/site/index.html"); await page.evaluate((h) => { document.body.innerHTML = h; }, html); await overlay();
  await page.evaluate(() => { document.getElementById("film-bar").style.display = "none"; }); await page.waitForTimeout(200);
}

const scenes = {
  async wrong() {
    await site(); await scrollTo("#desk .table", 24, 0.03);
    await say("Week 5 on a security desk run by AI agents. A new administrator account appears on three servers.");
    await mark("#outcome .stamp"); await say("The agent closes the alert. That was a mistake: the job behind this account had been switched off, and someone else was using it.");
    await mark("#slips li:first-child", 2); await say("The agent was not careless. The shared memory said this was expected. It used to be true.");
    await mark(null); await say("So we delete the outdated note, and ask the agent the same question again.", -1.5); await click("#moves button:nth-child(1)");
    await mark("#outcome .stamp"); await say("Still closed.", -0.5); await mark("#slips li:nth-child(2)", 2); await say("We deleted the bad memory. Nothing changed. It had already been copied.", 1);
  },
  async title() {
    await card(`<div style="height:1080px;display:flex;flex-direction:column;justify-content:center;padding:0 90px"><h1 style="font-size:250px">Recall Notice</h1><p style="font-size:54px;line-height:1.2;max-width:1500px;margin-top:50px">When a car part turns out faulty, the maker recalls the right cars. When a shared memory turns out wrong, which decisions do you recall?</p></div>`);
    await frame(7);
  },
  async family() {
    await site(); await scrollTo("#family", -40, 0.03);
    await say("After each shift, the shift lead writes notes for the next one. Nobody asked for copies."); await scrollTo("#chain", 30, 1.6);
    await say("But each new note rests on alerts that were closed because of an older note."); await scrollTo("#chain li:nth-child(4)", 60, 1.6);
    await say("One note became five. The same fact, in new words, with a new date and a new author.", 1);
  },
  async meko() {
    await meko("/datapacks/" + process.env.DESK + "/conversations/" + process.env.CONV);
    await say("The agents, their notes and their decisions live in Meko, a shared memory for agents. This is Meko's own screen for that alert.", 1);
    await page.evaluate(() => [...document.querySelectorAll("button")].filter((b) => /Decision trace/.test(b.textContent))[0].click()); await page.waitForTimeout(700);
    await say("Meko logged the search: five memories came back. Its screen shows only two today, because the recall later deleted the other three.", 1.5);
    await page.evaluate(() => { const b = [...document.querySelectorAll("button")].filter((b) => /Decision trace/.test(b.textContent))[1]; b.click(); }); await page.waitForTimeout(700);
    await page.evaluate(() => { const b = [...document.querySelectorAll("button")].filter((b) => /Decision trace/.test(b.textContent))[1]; b.scrollIntoView({ block: "center", behavior: "instant" }); }); await page.waitForTimeout(200);
    await say("So the exact text the agent read is saved as well, next to its verdict and its reason.", 2);
  },
  async trace() {
    await site(); await scrollTo("#trace", -40, 0.03); await say("Here is the same trace on one page. What was asked, what came back, what was concluded.", 1);
    await scrollTo("#walk > li:nth-child(4)", 480, 1.4); await mark("#walk > li:nth-child(4)", 6);
    await say("A trace shows what the agent saw. It does not show which note changed its answer. That is the last step, and it takes asking again.", 1);
  },
  async flip() {
    await site(); await scrollTo("#desk .table", 24, 0.03); await say("This time, take away the original and its three copies.", -1); await click("#moves button:nth-child(2)");
    await mark("#outcome .stamp"); await say("Now the verdict changes: ask the owner. This decision goes on the recall list.", 1);
  },
  async numbers() {
    await site("", 1.32); await scrollTo("#settings", 60, 0.03); await mark("#settings tbody tr:nth-child(1)", 0);
    await say("Our first two runs: 11 alerts closed by mistake, and 10 of those had also seen a copy.", 0.5);
    await mark("#settings tbody tr:nth-child(1) td:nth-child(3)", 0); await say("Deleting the original changed none of the 10.");
    await mark("#settings tbody tr:nth-child(1) td:nth-child(4)", 0); await say("Deleting the copies too changed all 11, and none of the 14 correct closings.");
    await scrollTo("#cause", -30, 1); await mark("#cause-text p:first-child", 10); await say("A fair objection: our own instructions pushed the agent this way. They said not to close what nothing explains.", 1);
    await scrollTo("#settings", 60, 1); await say("So we removed those instructions, fixed the pass mark in advance, and asked again. Also with a second model.", 0.5);
    await mark("#settings tbody", 0); await say("With the copies gone too, every mistake changed, in all four settings.");
    await mark("#settings tbody tr:nth-child(4) td:nth-child(3)", 0); await say("“Nothing changed” got weaker. In the third run, deleting only the original changed 3 of 7.", 1);
  },
  async cheaper() {
    await site("", 1.3); await page.evaluate(() => { document.getElementById("recall").open = true; document.querySelector("[value=cited_family]").click(); document.activeElement.blur(); }); await scrollTo("#recall", 10, 0.03); await mark("#tally", 6);
    await say("A cheaper way nearly ties: trust what the agent says it relied on. It finds all 8 here, but reopens 3 correct decisions for nothing.", 1);
    await page.evaluate(() => { document.querySelector("[value=replayed_family]").click(); document.activeElement.blur(); }); await mark("#tally", 6); await say("Best is both: use what the agent says as a shortlist, and ask again only about those.");
  },
  async recall() {
    await meko("/datapacks/" + process.env.DESK + "/memories/promoted");
    await say("The recall happens in Meko. The bad fact had been promoted to collective memory, where every agent finds it.", 0.5);
    await say("The recall withdrew it, with every copy, and promoted the corrections instead.", 1);
  },
  async notice() {
    await site("", 1.32); await scrollTo("#notice .paper", 24, 0.03); await say("The result is a notice: what went wrong, which notes to withdraw, which decisions to reopen.", 1);
    await scrollTo("#paper .sign", 760, 1.2); await say("A person signs it. The program never changes a decision.");
    await scrollTo("#notice", -10, 1); await mark("#recalled", 14); await say("What did not work: only 3 of 8 new searches found the correction, and one alert was closed by mistake again.", 1.5);
  },
  async alone() {
    const t = fs.readFileSync(path.join(__dirname, "alone.txt"), "utf8").trim();
    await card(`<pre style="margin:0;height:924px;padding:90px;background:#fff;font:400 38px/1.7 'Courier Prime';white-space:pre-wrap"><b>$ python3 tests/check_meko_alone.py</b>\n\n${t}</pre>`);
    await page.evaluate(() => { document.getElementById("film-bar").style.display = "flex"; });
    await say("Is Meko really the source? We copied the project without any record, and rebuilt the notice from Meko alone. It is identical.", 0.5);
  },
  async limits() {
    await site("", 1.42); await page.evaluate(() => { document.getElementById("limits").open = true; }); await scrollTo("#limits", 40, 0.03); await mark("#limits-text p:first-child", 8);
    await say("The limits: invented alerts, small numbers, two models from one maker. Every answer in the project is recorded, so you can check it.", 1);
  },
  async end() {
    await card(`<div style="height:1080px;display:flex;flex-direction:column;justify-content:center;padding:0 90px"><h1 style="font-size:170px">Recall Notice</h1><p style="font-size:54px;line-height:1.2;max-width:1500px;margin-top:44px;font-weight:700">Deleting a bad memory is not enough. Find its copies, then find the decisions.</p><p style="font-size:38px;line-height:1.35;margin-top:60px">Mosab, for ContextCon. Built on Meko by YugabyteDB, open-source local version.<br>Built with AI (Claude, by Anthropic). The company, people and alerts are invented.</p></div>`);
    await frame(7);
  },
};

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const b = await chromium.launch(), c = await b.newContext({ viewport: { width: W, height: H }, bypassCSP: true, colorScheme: "light" });
  await c.route(/^https?:/, (r) => (r.request().url().startsWith(UI + "/") ? r.continue() : r.abort()));
  page = await c.newPage();
  for (const [name, run] of Object.entries(scenes)) {
    if (ONLY && !ONLY.includes(name)) continue;
    const t = total; await run(); await cursor(false).catch(() => {}); at = [W * 0.62, 500];
    console.log(name, t.toFixed(1), "to", total.toFixed(1), "frames", n);
  }
  await b.close();
  fs.writeFileSync(path.join(OUT, "list.txt"), list.map(([f, s]) => `file '${f}'\nduration ${s.toFixed(5)}`).join("\n") + `\nfile '${list.at(-1)[0]}'\n`);
  const stamp = (s) => new Date(s * 1000).toISOString().slice(11, 23).replace(".", ",");
  if (!ONLY) fs.writeFileSync(path.join(__dirname, "captions.srt"), captions.map(([a, z, t], i) => `${i + 1}\n${stamp(a)} --> ${stamp(z)}\n${t}\n`).join("\n"));
  const out = ONLY ? path.join(OUT, "part.mp4") : path.join(__dirname, "recall-notice.mp4");
  execFileSync("nice", ["-n", "19", "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", path.join(OUT, "list.txt"), "-vf", `fps=${FPS},format=yuv420p`, "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-threads", "2", "-t", total.toFixed(2), "-movflags", "+faststart", out]);
  console.log("wrote", path.basename(out), total.toFixed(1), "s");
})();
