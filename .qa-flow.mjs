export default async function run(page, ui) {
  await page.waitForTimeout(2000);
  const antes = await page.evaluate(() => ({
    cards: document.querySelectorAll("#cards .card").length,
    painel: !!state.painel,
    sessoes: state.sessoes?.length,
    atividades: state.atividades?.length,
    feedback: document.querySelector("#form-feedback")?.innerText,
  }));
  let erroCarregar = null;
  try {
    await page.evaluate(async () => {
      await carregarTudo();
    });
  } catch (e) {
    erroCarregar = String(e);
  }
  const depois = await page.evaluate(() => ({
    cards: document.querySelectorAll("#cards .card").length,
    painel: !!state.painel,
    feedback: document.querySelector("#form-feedback")?.innerText,
  }));
  return { antes, erroCarregar, depois };
}
