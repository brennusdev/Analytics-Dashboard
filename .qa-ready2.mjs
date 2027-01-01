export default async function run(page, ui) {
  // instala espião via addInitScript? não disponível aqui; usa a própria página:
  // checa se o listener do app foi chamado checando state.periodo e se o form foi preenchido
  await page.waitForTimeout(1500);
  const r = await page.evaluate(() => ({
    formOk: document.querySelector('#form-sessao [name="data"]')?.value,
    ataOk: document.querySelector('#form-atividade [name="data"]')?.value,
    tabsComListener: typeof document.querySelector("[data-periodo]").onclick,
    painelState: state,
  }));
  // dispara um clique no tab "30 dias" para ver se o listener existe
  await page.locator('[data-periodo="30"]').click();
  await page.waitForTimeout(1000);
  const aposClique = await page.evaluate(() => ({
    periodo: state.periodo,
    cards: document.querySelectorAll("#cards .card").length,
  }));
  return { r, aposClique };
}
