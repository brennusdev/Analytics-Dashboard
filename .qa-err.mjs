export default async function run(page, ui) {
  const erros = [];
  page.on("pageerror", (e) => erros.push("pageerror: " + e.message));
  page.on("console", (m) => {
    if (m.type() === "error") erros.push("console: " + m.text());
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2500);
  const info = await page.evaluate(() => ({
    cards: document.querySelectorAll("#cards .card").length,
    feedback: document.querySelector("#form-feedback")?.innerText,
    painel: typeof state,
    painelVal:
      typeof state !== "undefined"
        ? { painel: !!state.painel, periodo: state.periodo }
        : null,
  }));
  return { erros, info };
}
