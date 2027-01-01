export default async function run(page, ui) {
  const r = await page.evaluate(async () => {
    const res = {};
    try {
      const painel = await api("/dashboard");
      state.painel = painel;
      const passos = [
        ["renderCards", () => renderCards(painel)],
        ["renderStatus", () => renderStatus(painel)],
        ["desenharGrafico", () => desenharGrafico(painel)],
        ["renderChartSummary", () => renderChartSummary(painel)],
        ["renderDesempenhoTipos", () => renderDesempenhoTipos(painel)],
        ["renderPotencialTipos", () => renderPotencialTipos(painel)],
        ["renderTipoEstudo", () => renderTipoEstudo(painel)],
        ["renderAnalise", () => renderAnalise(painel)],
        ["renderPrevisao", () => renderPrevisao(painel)],
        ["renderPlano", () => renderPlano(painel)],
        ["renderPorMes", () => renderPorMes(painel)],
        ["renderTabelas", () => renderTabelas()],
        ["preencherPerfil", () => preencherPerfil()],
      ];
      for (const [nome, fn] of passos) {
        try {
          fn();
          res[nome] = "ok";
        } catch (e) {
          res[nome] = "ERRO: " + e.message;
        }
      }
    } catch (e) {
      res.geral = "ERRO: " + e.message;
    }
    return res;
  });
  return r;
}
