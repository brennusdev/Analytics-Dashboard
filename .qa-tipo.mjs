export default async function run(page, ui) {
  await page.waitForTimeout(1200);
  const painel = page.locator(".panel", {
    hasText: "Quantidade de atividades por tipo de estudo",
  });
  await painel.scrollIntoViewIfNeeded();
  await page.waitForTimeout(400);
  const info = await painel.evaluate((el) => ({
    top: el.getBoundingClientRect().top,
    h: el.offsetHeight,
  }));
  await page.screenshot({ path: ".browser-v2-tipo.png" });
  return info;
}
