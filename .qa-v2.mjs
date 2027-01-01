export default async function run(page, ui) {
  // estado inicial
  const inicial = await page.evaluate(() => ({
    cards: document.querySelectorAll("#cards .card").length,
    periodoAtivo: document.querySelector("[data-periodo].active")?.dataset
      .periodo,
    tipoCards: document.querySelectorAll("#tipo-estudo .tipo-card").length,
    planoCols: document.querySelectorAll("#plano thead th").length,
    tooltipHidden: document
      .querySelector("#chart-tooltip")
      ?.classList.contains("hidden"),
  }));

  // clica em "90 dias"
  await page.locator('[data-periodo="90"]').click();
  await page.waitForTimeout(1200);
  const apos90 = await page.evaluate(() => ({
    periodoAtivo: document.querySelector("[data-periodo].active")?.dataset
      .periodo,
    descricao: document.querySelector("#periodo-descricao")?.textContent,
    aulas: document.querySelector("#cards .card .card-value")?.textContent,
  }));

  // clica em "Tudo" de volta
  await page.locator('[data-periodo="tudo"]').click();
  await page.waitForTimeout(1200);
  const aposTudo = await page.evaluate(() => ({
    periodoAtivo: document.querySelector("[data-periodo].active")?.dataset
      .periodo,
    aulas: document.querySelector("#cards .card .card-value")?.textContent,
  }));

  // passa o mouse no meio do gráfico para acionar o tooltip
  const canvas = page.locator("#chart-projecao");
  const box = await canvas.boundingBox();
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
  await page.waitForTimeout(300);
  const tooltip = await page.evaluate(() => ({
    visivel: !document
      .querySelector("#chart-tooltip")
      ?.classList.contains("hidden"),
    texto: document
      .querySelector("#chart-tooltip")
      ?.innerText?.replace(/\n/g, " | "),
  }));

  // screenshot no meio da página (painéis)
  await page.mouse.move(0, 0);
  await page.screenshot({ path: ".browser-v2-mid.png", fullPage: false });
  return { inicial, apos90, aposTudo, tooltip };
}
