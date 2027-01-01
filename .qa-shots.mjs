export default async function run(page, ui) {
  await page.waitForTimeout(1200);
  await page.screenshot({ path: ".browser-v2-top.png", fullPage: false });
  await page.evaluate(() => window.scrollTo(0, 900));
  await page.waitForTimeout(300);
  await page.screenshot({ path: ".browser-v2-mid.png" });
  await page.evaluate(() => window.scrollTo(0, 1800));
  await page.waitForTimeout(300);
  await page.screenshot({ path: ".browser-v2-low.png" });
  await page.evaluate(() => window.scrollTo(0, 2600));
  await page.waitForTimeout(300);
  await page.screenshot({ path: ".browser-v2-end.png" });
  return "ok";
}
