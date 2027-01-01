export default async function run(page, ui) {
  await page.waitForTimeout(1500);
  const info = await page.evaluate(() => ({
    ready: document.readyState,
    temCarregar: typeof carregarTudo,
    listeners: typeof window.__qa,
  }));
  // tenta inserir um listener novo de DOMContentLoaded e disparar
  const r = await page.evaluate(async () => {
    let chamou = false;
    document.addEventListener("DOMContentLoaded", () => {
      chamou = true;
    });
    return { chamouAoAcrescentarListener: chamou };
  });
  // procura se o script roda até o fim: define uma flag no final do arquivo? não;
  // checa se configurarPeriodo/configurarAcoes rodaram (signals)
  const sinais = await page.evaluate(() => ({
    tooltipCriado: !!chartGeom,
    periodoTabs: document.querySelectorAll("[data-periodo]").length,
    formDataPreenchida: document.querySelector('#form-sessao [name="data"]')
      ?.value,
  }));
  return { info, r, sinais };
}
