export default async function run(page, ui) {
  const cards = await page.locator("#cards .card").count();
  const status = await page.locator("#status-badge").innerText();
  const chartPoints = await page.evaluate(() => {
    const c = document.querySelector("#chart-projecao");
    return { w: c.width, h: c.height };
  });
  const analise = await page.locator("#analise .analysis-section").count();
  const previsaoRows = await page.locator("#previsao tbody tr").count();
  const sessaoRows = await page.locator("#tabela-sessoes tbody tr").count();

  // registra uma sessão pelo formulário
  const antes = await page.locator("#cards .card").first().innerText();
  await page.locator("#form-sessao input[name=duracao_min]").fill("45");
  await page.locator("#form-sessao input[name=conteudo]").fill("Sessão QA");
  await page.locator("#form-sessao button[type=submit]").click();
  await page.waitForTimeout(1200);
  const depois = await page.locator("#cards .card").first().innerText();
  const feedback = await page.locator("#form-feedback").innerText();

  // alterna para aba de atividade e registra
  await page.locator('.tab[data-tab="atividade"]').click();
  const atividadeVisivel = await page.locator("#form-atividade").isVisible();
  await page.locator("#form-atividade input[name=itens]").fill("10");
  await page.locator("#form-atividade input[name=acertos]").fill("9");
  await page.locator("#form-atividade input[name=titulo]").fill("QA exercício");
  await page.locator("#form-atividade button[type=submit]").click();
  await page.waitForTimeout(1200);
  const feedback2 = await page.locator("#form-feedback").innerText();

  // aba perfil
  await page.locator('.tab[data-tab="perfil"]').click();
  const perfilVisivel = await page.locator("#form-perfil").isVisible();
  const nomePerfil = await page
    .locator("#form-perfil input[name=nome]")
    .inputValue();

  return {
    cards,
    status,
    chartPoints,
    analise,
    previsaoRows,
    sessaoRows,
    antes: antes.replace(/\s+/g, " ").trim(),
    depois: depois.replace(/\s+/g, " ").trim(),
    feedback,
    atividadeVisivel,
    feedback2,
    perfilVisivel,
    nomePerfil,
  };
}
