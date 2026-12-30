export default async function run(page, ui) {
  const cards = await page.locator("#cards .card").count();
  const status = await page.locator("#status-badge").innerText();
  const aulasAntes = await page
    .locator("#cards .card")
    .first()
    .locator(".card-value")
    .innerText();

  // registra sessão via formulário
  await page.locator("#form-sessao input[name=duracao_min]").fill("45");
  await page
    .locator("#form-sessao input[name=conteudo]")
    .fill("Sessão QA SQLite");
  await page.locator("#form-sessao button[type=submit]").click();
  await page.waitForTimeout(1200);
  const feedback = await page.locator("#form-feedback").innerText();
  const aulasDepois = await page
    .locator("#cards .card")
    .first()
    .locator(".card-value")
    .innerText();

  // remove a sessão recém-criada pelo botão × da tabela
  const linhasAntes = await page.locator("#tabela-sessoes tbody tr").count();
  const primeiraLinha = await page
    .locator("#tabela-sessoes tbody tr")
    .first()
    .innerText();
  return {
    cards,
    status,
    aulasAntes,
    aulasDepois,
    feedback,
    linhasAntes,
    primeiraLinha: primeiraLinha.replace(/\s+/g, " ").trim().slice(0, 80),
  };
}
