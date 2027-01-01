export default async function run(page, ui) {
  const erros = [];
  page.on("pageerror", (e) => erros.push(e.message));
  const r = await page.evaluate(async () => {
    try {
      const resp = await fetch("/api/dashboard", {
        headers: { "Content-Type": "application/json" },
      });
      const texto = await resp.text();
      return {
        status: resp.status,
        len: texto.length,
        inicio: texto.slice(0, 120),
      };
    } catch (e) {
      return { erro: String(e) };
    }
  });
  // confere o bundle servido
  const js = await page.evaluate(async () => {
    const resp = await fetch("/static/app.js");
    const t = await resp.text();
    return {
      status: resp.status,
      len: t.length,
      temRenderTipo: t.includes("renderTipoEstudo"),
    };
  });
  return { r, js, erros };
}
