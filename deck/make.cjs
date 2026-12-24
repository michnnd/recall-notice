// node deck/make.cjs  (PLAYWRIGHT=path to Playwright)
const path = require("path"), { chromium } = require(process.env.PLAYWRIGHT || "playwright");
(async () => {
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1920, height: 1080 } });
  await p.goto("file://" + path.join(__dirname, "deck.html")); await p.waitForTimeout(500);
  console.log("slides that overflow:", await p.$$eval(".s", (s) => s.map((x, i) => [i + 1, x.scrollHeight, Math.max(...[...x.children].filter((c) => !c.classList.contains("foot")).map((c) => c.getBoundingClientRect().bottom - x.getBoundingClientRect().top))]).filter(([, h, bottom]) => h > 1080 || bottom > 1010)));
  await p.pdf({ path: path.join(__dirname, "recall-notice.pdf"), width: "1920px", height: "1080px", printBackground: true, preferCSSPageSize: true });
  if (process.argv[2]) for (const [i, s] of (await p.$$(".s")).entries()) await s.screenshot({ path: path.join(process.argv[2], `slide${i + 1}.png`) });
  await b.close();
})();
