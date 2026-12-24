// The film: real screens of the page and of Meko's own web UI, enlarged, with captions. No sound.
// Needs: Playwright (PLAYWRIGHT=path), ffmpeg, and a local Meko that holds the third run with its web UI on (MEKO_UI=http://127.0.0.1:7791).
// node video/film.cjs <empty folder for frames>
const fs = require("fs"), path = require("path"), { execFileSync } = require("child_process");
const { chromium } = require(process.env.PLAYWRIGHT || "playwright");
const ROOT = path.resolve(__dirname, ".."), OUT = process.argv[2], UI = process.env.MEKO_UI, ONLY = process.argv[3]?.split(",");
const font = (n) => fs.readFileSync(path.join(ROOT, "site/fonts", n)).toString("base64");
const F4 = font("archivo-narrow-latin-400-normal.woff2"), F7 = font("archivo-narrow-latin-700-normal.woff2");
const FPS = 30, W = 1920, H = 1080, BAR = 156;
const list = []; let n = 0, page, at = [W * 0.62, 500], total = 0;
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
async function mark(...sels) {
  await page.evaluate(([sels, pad]) => {
    const m = document.getElementById("film-mark"), es = sels.flatMap((s) => (s ? [...document.querySelectorAll(s)] : []));
    if (!es.length) { m.style.display = "none"; return; }
    const r = es.map((e) => e.getBoundingClientRect()), l = Math.min(...r.map((x) => x.left)) - pad, t = Math.min(...r.map((x) => x.top)) - pad;
    Object.assign(m.style, { display: "block", left: l + "px", top: t + "px", width: Math.max(...r.map((x) => x.right)) + pad - l + "px", height: Math.max(...r.map((x) => x.bottom)) + pad - t + "px" });
  }, [sels, 10]);
}
// The camera: move and enlarge the page so that these elements fill the picture above the caption. The text is drawn again at that size.
let cam = [1, 0, 0];
const put = ([k, x, y]) => page.evaluate(([k, x, y]) => { document.body.style.transformOrigin = "0 0"; document.body.style.transform = `translate(${x}px, ${y}px) scale(${k})`; }, [k, x, y]);
async function look(sels, { seconds = 0.8, max = 2.7, top = false } = {}) {
  await mark(null);
  const box = await page.evaluate(([sels, [k, x, y]]) => {
    const r = sels.flatMap((s) => [...document.querySelectorAll(s)]).map((e) => e.getBoundingClientRect());
    const l = Math.min(...r.map((x) => x.left)), t = Math.min(...r.map((x) => x.top));
    return [(l - x) / k, (t - y) / k, (Math.max(...r.map((x) => x.right)) - l) / k, (Math.max(...r.map((x) => x.bottom)) - t) / k];
  }, [[sels].flat(), cam]);
  const [l, t, w, h] = box, VH = H - BAR, k = Math.min(max, (W - 120) / w, top ? 99 : (VH - 70) / h);
  const to = [k, (W - w * k) / 2 - l * k, (top ? 40 : (VH - h * k) / 2) - t * k], from = cam, steps = Math.round(seconds * 24);
  for (let i = 1; i <= steps; i++) { cam = [0, 1, 2].map((j) => from[j] + (to[j] - from[j]) * ease(i / steps)); await put(cam); await frame(1 / 24); }
  cam = to; await put(cam); if (captions.length && steps) captions[captions.length - 1][1] = total;
  return k;
}
async function click(sel) {
  const h = page.locator(sel).first(), b = await h.boundingBox(), from = [...at], to = [b.x + b.width * 0.6, b.y + b.height * 0.55];
  for (let i = 1; i <= 20; i++) { at = [0, 1].map((k) => from[k] + (to[k] - from[k]) * ease(i / 20)); await cursor(true); await frame(1 / FPS); }
  await frame(0.25); await h.evaluate((e) => e.click()); await page.waitForTimeout(400);
  if (captions.length) captions[captions.length - 1][1] = total;
}
async function ready(hash, css) {
  await page.goto("about:blank"); await page.goto(hash); cam = [1, 0, 0];
  await page.addStyleTag({ content: "html,body{overflow:visible!important} html{overflow:hidden!important;scrollbar-width:none} .stamp.hit{animation:none!important} .left{position:static!important} " + (css || "") });
}
async function site(css) { await ready("file://" + ROOT + "/site/index.html", css); await page.waitForTimeout(300); await overlay(); }
async function meko(p, css) { await ready(UI + p, css); await page.waitForTimeout(2500); await overlay(); }
async function card(html) {
  await ready("file://" + ROOT + "/site/index.html"); await page.evaluate((h) => { document.body.innerHTML = h; }, html); await overlay();
  await page.evaluate(() => { document.getElementById("film-bar").style.display = "none"; }); await page.waitForTimeout(200);
}

// One shot: a caption, what the camera goes to, and what is framed in red once it is there.
async function shot(text, sels, { box, extra = 0, ...how } = {}) {
  await page.evaluate((t) => { document.getElementById("film-bar").textContent = t; }, text);
  const from = total, read = Math.max(3.6, text.split(/\s+/).length * 0.35 + 1.3) + extra;
  captions.push([from, 0, text]);
  if (sels) { await cursor(false); await look(sels, how); } else await mark(null);
  if (box) await mark(...[box].flat());
  await frame(Math.max(1.8, from + read - total)); captions[captions.length - 1][1] = total;
}
const cut = { seconds: 0 };
// In Meko the column is made narrower, so that its text can be shown larger. Nothing else on its screen is changed.
const NARROW = "main{overflow:visible!important;width:1000px!important;flex:none!important;height:auto!important} *:has(main){overflow:visible!important}";
// The table with larger letters.
const TABLE = "#settings thead th,#settings tbody th{font-size:1.4rem!important} #settings td{font-size:1.9rem!important} #settings tbody th{width:23rem;max-width:23rem!important} #settings th,#settings td{padding:.7rem .6rem .7rem 1rem!important}";
const row = (n, c) => `#settings tbody tr:nth-child(${n})` + (c ? ` td:nth-child(${c})` : "");

const scenes = {
  async wrong() {
    await site();
    await shot("Week 5 on a security desk run by AI agents. A new administrator account appears on three servers.", "#sheet", cut);
    await shot("The agent closes the alert. A mistake: the job behind this account had been switched off, and someone else was using it.", ["#outcome", "#moves"], { box: "#outcome .stamp" });
    await shot("The shared memory said this was expected. It used to be true.", ".notes h2, #slips li:nth-child(1)");
    await shot("So we delete the outdated note, and ask the same question again.", ["#outcome", "#moves"], { extra: -1 }); await click("#moves button:nth-child(1)");
    await shot("Still closed.", null, { box: "#outcome .stamp", extra: -0.6 });
    await shot("We deleted the bad memory. Nothing changed. It had already been copied.", ["#slips li:nth-child(1)", "#slips li:nth-child(2)"], { extra: 0.8 });
  },
  async title() {
    await card(`<div style="height:1080px;display:flex;flex-direction:column;justify-content:center;padding:0 90px"><h1 style="font-size:250px">Recall Notice</h1><p style="font-size:58px;line-height:1.2;max-width:1560px;margin-top:50px">When a car part turns out faulty, the maker recalls the right cars. When a shared memory turns out wrong, which decisions do you recall?</p></div>`);
    await frame(6.5);
  },
  async family() {
    await site(".chain li{margin-left:calc(var(--g) * 1.2rem)!important}");
    await shot("After each shift, a lead writes notes for the next one. Each new note rests on alerts closed because of an older note.", ["#chain li:nth-child(1) > *", "#chain li:nth-child(2) > *"], cut);
    await shot("One note became five: the same fact in new words, with a new date and a new author.", ["#chain li:nth-child(5) > *", "#chain li:nth-child(6) > *"], { extra: 0.5 });
  },
  async meko() {
    await meko("/datapacks/" + process.env.DESK + "/conversations/" + process.env.CONV, NARROW);
    await page.evaluate(() => {
      const traces = [...document.querySelectorAll("button")].filter((b) => /Decision trace/.test(b.textContent)); traces.forEach((b) => b.click());
      const [a, b] = document.querySelectorAll("[id^=turn-]"); a.id = "turn1"; b.id = "turn2";
    });
    await page.waitForTimeout(700);
    await page.evaluate(() => {
      const name = (e, n) => e.setAttribute("data-film", n), search = [...turn1.querySelectorAll("button")].find((b) => /context_search/.test(b.textContent));
      name(search, "search"); name(search.closest("section"), "looked"); name(turn1.querySelector("ol"), "left"); name(turn1.children[1], "asked");
      const read = turn2.children[1], agent = turn2.children[2]; name(read, "read"); name(agent, "agent"); name([...turn2.querySelectorAll("section")][1], "why");
    });
    await shot("The agents keep their shared memory in Meko. This is its own screen for that alert.", ["main h2", "[data-film=asked]"], { ...cut, max: 2 });
    await shot("Its log names five ordinary notes: three copies and two others. The original came separately, from collective memory.", "[data-film=looked]", { box: "[data-film=search]", max: 2 });
    await shot("The recall later deleted the copies, so two are left.", null, { box: "[data-film=left] li span" });
    await shot("So we also save the exact text the agent read, original included.", ["[data-film=read]", "[data-film=agent]"], { max: 2 });
  },
  async trace() {
    await site("#walk{width:46rem} .walk > li{grid-template-columns:9rem minmax(0,1fr)!important} #trace{margin-bottom:20rem}");
    await shot("A trace shows what the agent saw, not which note changed its answer. For that, you have to ask again.", "#walk > li:nth-child(4)", { ...cut, max: 2.2 });
  },
  async flip() {
    await site();
    await shot("So take away the original and its three copies.", ["#outcome", "#moves"], { ...cut, extra: -0.8 }); await click("#moves button:nth-child(2)");
    await shot("Now the verdict changes: ask the owner. This decision goes on the recall list.", null, { box: "#outcome .stamp" });
  },
  async numbers() {
    await site(TABLE);
    await shot("That alert is from our third run. In the first two, 11 alerts were closed by mistake, and 10 had also seen a copy.", ["#settings thead", row(1), row(2)], { ...cut, box: row(1, 2) });
    await shot("Deleting the original changed none of the 10. Deleting the copies too changed all 11.", null, { box: [row(1, 3), row(1, 4)] });
    await shot("Our own instructions invited this. So we took them out, and tried a second model too.", "#settings", { max: 1.7 });
    await shot("Without the copies, every mistake still changed. But in the third run, deleting only the original changed 3 of 7.", null, { box: row(4, 3) });
  },
  async cheaper() {
    await site(".recall-cols{grid-template-columns:17.5rem 34rem!important} .weeks{grid-template-columns:repeat(5,1fr)}"); await page.evaluate(() => { document.getElementById("recall").open = true; document.querySelector("[value=cited_family]").click(); document.activeElement.blur(); scrollTo(0, 0); });
    await page.evaluate(() => { [...document.querySelectorAll(".ticket")].find((t) => /A-504/.test(t.textContent)).id = "t504"; document.querySelector("[value=cited_family]").closest("label").id = "cited"; });
    await shot("A cheaper way nearly ties: trust what the agent says it relied on. Use that as a shortlist, and ask again only about those.", ["#cited", "#tally"], { ...cut, box: "#tally" });
    await shot("One of that run's 8 mistakes, A-504, is different: the old fact never covered that server. The agent stretched it.", ["#t504", ".weeks > div:nth-child(4) .ticket:nth-of-type(4)"], { box: "#t504", max: 2.7 });
  },
  async recall() {
    await meko("/datapacks/" + process.env.DESK + "/memories/promoted", NARROW);
    await page.evaluate(() => { const r = [...document.querySelectorAll("main p")].filter((p) => /./.test(p.textContent)); r.filter((p) => /^Correction/.test(p.textContent)).forEach((p) => p.parentElement.setAttribute("data-film", "fix")); r.slice(-1)[0].closest(".divide-y").setAttribute("data-film", "list"); });
    await shot("The bad facts were shared with every agent. The recall withdrew them and their copies, and promoted corrections.", "[data-film=list]", { ...cut, box: "[data-film=fix]", max: 2 });
  },
  async notice() {
    await site("#notice{grid-template-columns:46rem 22rem!important} .paper{padding:1.6rem!important} #notice{margin-bottom:30rem}");
    await shot("The result is a notice: what went wrong, what to withdraw, which decisions to reopen.", [".paper .band", ".paper table tbody tr:nth-child(1)"], { ...cut, max: 2.3 });
    await shot("A person signs it. The program never changes a decision.", ".paper .sign", { max: 2.3 });
    await page.evaluate(() => { const [a, b, c] = document.querySelectorAll("#recalled p"); b.id = "r2"; c.id = "r3"; });
    await shot("What did not work: only 3 of 8 new searches found the correction, and one alert was closed by mistake again.", ["#r2", "#r3"], { max: 2.7, extra: 0.3 });
  },
  async alone() {
    const t = fs.readFileSync(path.join(__dirname, "alone.txt"), "utf8").trim();
    await card(`<pre style="margin:0;height:924px;padding:150px 90px;background:#fff;font:400 54px/1.7 'Courier Prime';white-space:pre-wrap"><b>$ python3 tests/check_meko_alone.py</b>\n\n${t}</pre>`);
    await page.evaluate(() => { document.getElementById("film-bar").style.display = "flex"; });
    await shot("We removed every record from a copy of the project, and rebuilt the notice from Meko alone. Identical.");
  },
  async end() {
    await card(`<div style="height:1080px;display:flex;flex-direction:column;justify-content:center;padding:0 90px"><h1 style="font-size:170px">Recall Notice</h1><p style="font-size:58px;line-height:1.2;max-width:1560px;margin-top:44px;font-weight:700">Deleting a bad memory is not enough. Find its copies, then find the decisions.</p><p style="font-size:42px;line-height:1.35;margin-top:56px;max-width:1650px">The limits: invented company and alerts, small numbers, two models from one maker.</p><p style="font-size:42px;line-height:1.35;margin-top:30px;max-width:1650px">Mosab, for ContextCon. Built on Meko by YugabyteDB, open-source local version.<br>Built with AI (Claude, by Anthropic).</p></div>`);
    await frame(8.5);
  },
};

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const b = await chromium.launch(), c = await b.newContext({ viewport: { width: W, height: H }, bypassCSP: true, colorScheme: "light" });
  await c.route(/^https?:/, (r) => (r.request().url().startsWith(UI + "/") ? r.continue() : r.abort()));
  page = await c.newPage();
  for (const [name, run] of Object.entries(scenes)) {
    if (ONLY && !ONLY.includes(name)) continue;
    const t = total; await run(); at = [W * 0.62, 500];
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
