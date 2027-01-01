export default async function run(page, ui) {
  await page.addInitScript(() => {
    window.__erros = [];
    window.addEventListener("error", (e) =>
      window.__erros.push("error: " + e.message),
    );
    window.addEventListener("unhandledrejection", (e) =>
      window.__erros.push(
        "rejection: " + ((e.reason && e.reason.message) || e.reason),
      ),
    );
    document.addEventListener("DOMContentLoaded", () =>
      window.__erros.push("DCL disparou"),
    );
  });
  await page.goto("http://127.0.0.1:8000/", { waitUntil: "load" });
  await page.waitForTimeout(2000);
  const r = await page.evaluate(() => ({
    erros: window.__erros,
    cards: document.querySelectorAll("#cards .card").length,
    painel: !!state.painel,
    readState: document.readyState,
  }));
  return r;
}
