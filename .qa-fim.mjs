export default async function run(page, ui) {
  await page.waitForTimeout(1200);
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await page.waitForTimeout(500);
  await page.screenshot({ path: ".browser-v2-fim.png" });
  return "ok";
}
