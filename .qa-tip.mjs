export default async function run(page, ui) {
  await page.waitForTimeout(800);
  const canvas = page.locator("#chart-projecao");
  await canvas.scrollIntoViewIfNeeded();
  const box = await canvas.boundingBox();
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
  await page.waitForTimeout(400);
  const t1 = await page.evaluate(() => ({
    visivel: !document
      .querySelector("#chart-tooltip")
      ?.classList.contains("hidden"),
    texto: document
      .querySelector("#chart-tooltip")
      ?.innerText?.replace(/\n/g, " | "),
    geom: chartGeom ? { n: chartGeom.n, cw: chartGeom.cw } : null,
  }));
  await page.mouse.move(box.x + box.width * 0.8, box.y + box.height * 0.5);
  await page.waitForTimeout(300);
  const t2 = await page.evaluate(() =>
    document.querySelector("#chart-tooltip")?.innerText?.replace(/\n/g, " | "),
  );
  await page.screenshot({
    path: ".browser-v2-graph.png",
    clip: { x: 0, y: Math.max(0, box.y - 80), width: 1440, height: 560 },
  });
  await page.mouse.move(0, 0);
  return { t1, t2 };
}
