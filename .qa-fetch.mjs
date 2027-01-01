export default async function run(page, ui) {
  // instrumenta fetch antes de recarregar
  await page.addInitScript(() => {
    window.__fetches = [];
    const orig = window.fetch;
    window.fetch = function (...args) {
      const url = typeof args[0] === "string" ? args[0] : args[0]?.url;
      const p = orig.apply(this, args);
      p.then(
        (r) => window.__fetches.push([url, r.status]),
        (e) => window.__fetches.push([url, "ERR " + e.message]),
      );
      return p;
    };
  });
  await page.goto("http://127.0.0.1:8000/", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2500);
  const r = await page.evaluate(() => ({
    fetches: window.__fetches,
    cards: document.querySelectorAll("#cards .card").length,
    painel: !!state.painel,
    feedback: document.querySelector("#form-feedback")?.innerText,
  }));
  return r;
}
