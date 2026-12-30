/* app.js — Dashboard de Performance de Estudo
 * Consome a API (/api/dashboard, /api/perfil, /api/sessoes, /api/atividades).
 * As métricas do ensino de chinês (HSK 3.0) são usadas apenas como escala de referência.
 */

const API = "/api";
const state = {
  painel: null,
  perfil: null,
  sessoes: [],
  atividades: [],
  periodo: "tudo",
};

const SKILL_LABELS = {
  vocabulario: "Vocabulário",
  audicao: "Audição",
  leitura: "Leitura",
  escrita: "Escrita",
  fala: "Fala",
};

/* ----------------------------- utilidades ----------------------------- */
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

async function api(path, options = {}) {
  const resp = await fetch(API + path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      const body = await resp.json();
      detail =
        typeof body.detail === "string"
          ? body.detail
          : JSON.stringify(body.detail);
    } catch (_) {
      /* ignora */
    }
    throw new Error(detail || `Erro ${resp.status}`);
  }
  return resp.status === 204 ? null : resp.json();
}

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtDur(min) {
  const m = Math.round(Number(min) || 0);
  const h = Math.floor(m / 60);
  const r = m % 60;
  if (h && r) return `${h}h${String(r).padStart(2, "0")}min`;
  if (h) return `${h}h`;
  return `${r}min`;
}

function fmtHoras(h) {
  const v = Number(h) || 0;
  return `${v.toFixed(1)} h`;
}

function fmtData(iso) {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${y}`;
}

function fmtMes(ym) {
  const [y, m] = ym.split("-");
  const nomes = [
    "jan",
    "fev",
    "mar",
    "abr",
    "mai",
    "jun",
    "jul",
    "ago",
    "set",
    "out",
    "nov",
    "dez",
  ];
  return `${nomes[Number(m) - 1]}/${y.slice(2)}`;
}

function fmtCurto(h) {
  const v = Number(h) || 0;
  return Number.isInteger(v) ? `${v}h` : `${v.toFixed(1)}h`;
}

function pctClass(v) {
  if (v >= 80) return "good";
  if (v >= 60) return "warn";
  return "bad";
}

function hojeISO() {
  return new Date().toISOString().slice(0, 10);
}

/* ----------------------------- carregamento ----------------------------- */
async function carregarTudo() {
  try {
    const query = state.periodo && state.periodo !== "tudo" ? `?periodo=${encodeURIComponent(state.periodo)}` : "";
    const [painel, perfil, sessoes, atividades] = await Promise.all([
      api(`/dashboard${query}`),
      api("/perfil"),
      api("/sessoes"),
      api("/atividades"),
    ]);
    state.painel = painel;
    state.perfil = perfil;
    state.sessoes = sessoes;
    state.atividades = atividades;
    renderizar();
  } catch (err) {
    mostrarFeedback(`Erro ao carregar dados: ${err.message}`, true);
  }
}

function renderizar() {
  const p = state.painel;
  if (!p) return;
  renderCards(p);
  renderStatus(p);
  desenharGrafico(p);
  renderChartSummary(p);
  renderDesempenhoTipos(p);
  renderPotencialTipos(p);
  renderTipoEstudo(p);
  renderAnalise(p);
  renderPrevisao(p);
  renderPlano(p);
  renderPorMes(p);
  renderTabelas();
  preencherPerfil();
}

/* ------------------------------- cards -------------------------------- */
function renderCards(p) {
  const r = p.resumo;
  const items = [
    {
      label: "Aulas",
      value: r.aulas,
      foot: `${r.revisoes} revisões · ${r.autoestudo} autoestudos`,
    },
    {
      label: "Atividades",
      value: r.atividades,
      foot: `${r.atividades_abertas} atividades abertas`,
    },
    {
      label: "Exercícios",
      value: r.exercicios,
      foot: `${r.testes} testes · ${r.simuladas} simulados`,
    },
    {
      label: "Horas de estudo",
      value: fmtHoras(r.horas_estudo),
      foot: `${r.dias_decorridos} dias acompanhados`,
    },
    {
      label: "Horas de aula",
      value: fmtHoras(r.horas_aula),
      foot: `${fmtDur(r.minutos_exercicio)} em exercícios`,
    },
    {
      label: "Desempenho médio",
      value: `${p.desempenho.percentual}%`,
      foot: `${p.desempenho.acertos}/${p.desempenho.itens} itens corretos`,
    },
    {
      label: "Nível estimado",
      value: `Banda ${p.bandas.atual.banda}`,
      foot: `${p.bandas.atual.estagio} · ${p.bandas.atual.cefr} · ${p.bandas.atual.progresso}% da banda`,
    },
  ];
  $("#cards").innerHTML = items
    .map(
      (it) => `
      <div class="card">
        <div class="card-label">${esc(it.label)}</div>
        <div class="card-value">${esc(it.value)}</div>
        <div class="card-foot">${esc(it.foot)}</div>
      </div>`,
    )
    .join("");
}

/* ------------------------------- status ------------------------------- */
function renderStatus(p) {
  const d = p.diagnostico;
  const badge = $("#status-badge");
  badge.textContent = d.rotulo;
  badge.className = `badge ${d.status}`;
  $("#status-title").textContent =
    `${p.perfil.nome} — ${p.projecao.percentual_meta}% da meta (banda ${p.perfil.meta_hsk})`;
  $("#status-summary").textContent =
    `Ritmo observado: ${fmtDur(p.projecao.ritmos.observado_semana_min)}/semana · ` +
    `previsto: ${fmtDur(p.projecao.ritmos.previsto_semana_min)}/semana · ` +
    `projetado: ${fmtDur(p.projecao.ritmos.projetado_semana_min)}/semana`;

  $("#meta-semana").textContent = fmtDur(p.resumo.meta_semana_minutos);
  $("#semana-feita").textContent = fmtDur(p.resumo.semana_atual_minutos);
  $("#semana-pct").textContent = `${p.resumo.cumprimento_semana}%`;
  $("#dias-ativos").textContent =
    `${p.consistencia.dias_ativos_28}/28 (${p.consistencia.taxa_dias_ativos}%)`;
}

/* ------------------------------- gráfico ------------------------------ */
let chartGeom = null;

function desenharGrafico(p) {
  const canvas = $("#chart-projecao");
  const wrap = canvas.parentElement;
  const dpr = window.devicePixelRatio || 1;
  const W = Math.max(320, wrap.clientWidth);
  const H = 360;
  canvas.width = W * dpr;
  canvas.height = H * dpr;
  canvas.style.height = `${H}px`;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);

  const series = p.projecao.series;
  const previsto = series.previsto || [];
  const projetado = series.projetado || [];
  const potencial = series.potencial || [];
  chartGeom = null;
  if (!previsto.length) return;

  const padL = 56,
    padR = 18,
    padT = 18,
    padB = 34;
  const cw = W - padL - padR;
  const ch = H - padT - padB;
  const yMax = Math.max(1, p.projecao.horas_meta);
  const n = previsto.length;
  const xOf = (i) => padL + (n === 1 ? cw / 2 : (i / (n - 1)) * cw);
  const yOf = (v) => padT + ch - (Math.min(v, yMax) / yMax) * ch;
  chartGeom = { W, H, padL, padR, padT, padB, cw, ch, yMax, n, xOf, yOf, previsto, projetado, potencial };

  // grid horizontal + rótulos Y
  ctx.font = "11px Segoe UI, Arial, sans-serif";
  ctx.textBaseline = "middle";
  const passos = 5;
  for (let s = 0; s <= passos; s++) {
    const v = (yMax / passos) * s;
    const y = yOf(v);
    ctx.strokeStyle = "rgba(147, 163, 192, 0.14)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padL, y);
    ctx.lineTo(W - padR, y);
    ctx.stroke();
    ctx.fillStyle = "#93a3c0";
    ctx.textAlign = "right";
    ctx.fillText(`${fmtCurto(v)}`, padL - 8, y);
  }

  // rótulos X (até 6 datas)
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  const passoX = Math.max(1, Math.ceil(n / 6));
  for (let i = 0; i < n; i += passoX) {
    const iso = previsto[i].data;
    const [y, m] = iso.split("-");
    ctx.fillStyle = "#93a3c0";
    ctx.fillText(`${m}/${y.slice(2)}`, xOf(i), H - padB + 8);
  }

  // linha vertical "hoje"
  const idxHoje = previsto.findIndex((pt) => pt.data >= p.projecao.hoje);
  if (idxHoje >= 0) {
    const xh = xOf(idxHoje);
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = "rgba(232, 238, 252, 0.45)";
    ctx.beginPath();
    ctx.moveTo(xh, padT);
    ctx.lineTo(xh, padT + ch);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#e8eefc";
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText("hoje", xh + 4, padT + 2);
  }

  const drawLine = (pts, color, width, dash = []) => {
    if (!pts.length) return;
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.lineJoin = "round";
    ctx.beginPath();
    pts.forEach((pt, i) => {
      const x = xOf(i);
      const y = yOf(pt.horas);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.setLineDash([]);
  };

  // preenchimento suave do potencial máximo
  if (potencial.length) {
    const grad = ctx.createLinearGradient(0, padT, 0, padT + ch);
    grad.addColorStop(0, "rgba(52, 211, 153, 0.16)");
    grad.addColorStop(1, "rgba(52, 211, 153, 0.0)");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.moveTo(xOf(0), yOf(potencial[0].horas));
    potencial.forEach((pt, i) => ctx.lineTo(xOf(i), yOf(pt.horas)));
    ctx.lineTo(xOf(potencial.length - 1), padT + ch);
    ctx.lineTo(xOf(0), padT + ch);
    ctx.closePath();
    ctx.fill();
  }

  drawLine(previsto, "#fbbf24", 2, [6, 5]);
  drawLine(potencial, "#34d399", 2);
  drawLine(projetado, "#4f8cff", 2.6);

  // ponto de "hoje" no projetado
  if (idxHoje >= 0 && projetado[idxHoje]) {
    ctx.fillStyle = "#4f8cff";
    ctx.beginPath();
    ctx.arc(xOf(idxHoje), yOf(projetado[idxHoje].horas), 4.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#0b1220";
    ctx.lineWidth = 2;
    ctx.stroke();
  }
}

function configurarTooltipGrafico() {
  const canvas = $("#chart-projecao");
  const tip = $("#chart-tooltip");
  if (!canvas || !tip) return;

  const esconder = () => tip.classList.add("hidden");
  const mostrar = (idx) => {
    if (!chartGeom || idx < 0 || idx >= chartGeom.n) {
      esconder();
      return;
    }
    const g = chartGeom;
    const linha = (rotulo, cor, valor) =>
      `<div class="tip-row"><span><i class="tip-dot" style="background:${cor}"></i>${rotulo}</span><strong>${valor}</strong></div>`;
    tip.innerHTML =
      `<strong>${fmtData(g.previsto[idx].data)}</strong>` +
      linha("Previsto", "#fbbf24", fmtCurto(g.previsto[idx]?.horas ?? 0)) +
      linha("Projetado", "#4f8cff", fmtCurto(g.projetado[idx]?.horas ?? 0)) +
      linha("Potencial máximo", "#34d399", fmtCurto(g.potencial[idx]?.horas ?? 0));
    tip.classList.remove("hidden");
    const rect = canvas.getBoundingClientRect();
    const x = g.xOf(idx);
    const larguraTip = tip.offsetWidth;
    const posX = Math.min(
      Math.max(8, x - larguraTip / 2),
      rect.width - larguraTip - 8,
    );
    tip.style.left = `${posX}px`;
    tip.style.top = `${g.padT + 6}px`;
  };
  const indicePorEvento = (ev) => {
    if (!chartGeom) return -1;
    const rect = canvas.getBoundingClientRect();
    const x = ev.clientX - rect.left;
    const g = chartGeom;
    const frac = (x - g.padL) / Math.max(1, g.cw);
    return Math.round(Math.max(0, Math.min(1, frac)) * (g.n - 1));
  };
  canvas.addEventListener("mousemove", (ev) => mostrar(indicePorEvento(ev)));
  canvas.addEventListener("mouseleave", esconder);
}

function renderChartSummary(p) {
  const pr = p.projecao;
  const atraso = pr.dias_atraso_projetado;
  let textoAtraso = "No prazo previsto";
  if (atraso === null || atraso === undefined)
    textoAtraso = "Sem ritmo projetado";
  else if (atraso > 0) textoAtraso = `${atraso} dias de atraso`;
  else if (atraso < 0) textoAtraso = `${Math.abs(atraso)} dias de adiantamento`;

  const boxes = [
    {
      t: "Horas realizadas",
      v: `${pr.realizado_hoje.toFixed(1)} h`,
      s: `de ${pr.horas_meta} h da meta (${pr.percentual_meta}%)`,
    },
    {
      t: "Previsto para hoje",
      v: `${pr.percentual_previsto}%`,
      s: `da meta (${fmtDur(pr.ritmos.previsto_semana_min)}/semana)`,
    },
    {
      t: "Data-meta planejada",
      v: fmtData(pr.data_meta),
      s: `${pr.dias_restantes_meta} dias restantes`,
    },
    {
      t: "Data projetada (ritmo atual)",
      v: fmtData(pr.data_projetada),
      s: textoAtraso,
    },
    {
      t: "Potencial máximo",
      v: `Banda ${p.potencial.nivel}`,
      s: `${p.potencial.estagio} · ${p.potencial.cefr} · até ${p.potencial.horas_potenciais_ate_meta} h`,
    },
    {
      t: "Vocabulário dominado",
      v: `${p.resumo.palavras_conhecidas} palavras`,
      s: `${p.resumo.percentual_vocabulario}% da meta (${p.perfil.meta_palavras} palavras)`,
    },
  ];
  $("#chart-summary").innerHTML = boxes
    .map(
      (b) =>
        `<div class="box">${esc(b.t)}<strong>${esc(b.v)}</strong><span class="muted">${esc(b.s)}</span></div>`,
    )
    .join("");
}

/* ------------------------- desempenho por tipo ------------------------ */
function renderDesempenhoTipos(p) {
  const porHab = p.desempenho.por_habilidade || {};
  const rotulos = {
    vocabulario: "Vocabulário",
    audicao: "Audição",
    leitura: "Leitura",
    escrita: "Escrita",
    fala: "Fala",
  };
  const linhas = Object.keys(rotulos).map((k) => {
    const d = porHab[k];
    const pct = d ? d.percentual : 0;
    const detalhe = d ? `${d.acertos}/${d.itens} itens` : "sem registros";
    return `
      <div class="bar-row">
        <div class="bar-head"><span>${esc(rotulos[k])}</span><strong>${pct}%</strong></div>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, pct)}%"></div></div>
        <div class="bar-sub">${esc(detalhe)}</div>
      </div>`;
  });
  $("#desempenho-tipos").innerHTML =
    linhas.join("") +
    `<p class="muted">Tendência: <strong>${p.desempenho.tendencia > 0 ? "+" : ""}${p.desempenho.tendencia} p.p.</strong> · Total: ${p.desempenho.acertos}/${p.desempenho.itens} itens (${p.desempenho.percentual}%)</p>`;
}

/* ------------------------- potencial por tipo ------------------------- */
function renderPotencialTipos(p) {
  const habilidades = p.potencial.habilidades || [];
  const linhas = habilidades.map((h) => {
    const desempenho =
      h.desempenho === null || h.desempenho === undefined ? null : h.desempenho;
    return `
      <div class="bar-row">
        <div class="bar-head">
          <span>${esc(h.rotulo)}</span>
          <strong>${h.potencial}% <span class="muted">(teto)</span></strong>
        </div>
        <div class="bar-track">
          <div class="bar-fill pot" style="width:${Math.min(100, h.potencial)}%"></div>
          ${desempenho !== null ? `<span class="bar-mark" style="left:${Math.min(100, desempenho)}%" title="Desempenho atual"></span>` : ""}
        </div>
        <div class="bar-sub">
          ${desempenho !== null ? `Desempenho atual: ${desempenho}%` : "Sem exercícios registrados"}
          ${h.lacuna > 0 ? ` · lacuna até o teto: ${h.lacuna} p.p.` : ""}
        </div>
      </div>`;
  });
  $("#potencial-tipos").innerHTML =
    linhas.join("") +
    `<p class="muted">Média dos tetos: <strong>${p.potencial.media_habilidades}%</strong>. ${esc(p.potencial.observacao)}</p>`;
}

/* --------------------- quantidade por tipo de estudo ------------------ */
function renderTipoEstudo(p) {
  const porTipo = p.resumo.por_tipo_estudo || {};
  const total = Object.values(porTipo).reduce((a, b) => a + b, 0);
  const mais = p.resumo.tipo_mais_estudado;
  const menos = p.resumo.tipo_menos_estudado;
  const cards = Object.keys(SKILL_LABELS)
    .map((k) => {
      const qtd = porTipo[k] || 0;
      const pct = total ? Math.round((qtd / total) * 100) : 0;
      const classes = ["tipo-card", k === mais ? "mais" : "", k === menos ? "menos" : ""]
        .filter(Boolean)
        .join(" ");
      const marca = k === mais ? " · mais estudado" : k === menos ? " · menos estudado" : "";
      return `
        <div class="${classes}">
          <div class="tipo-label">${esc(SKILL_LABELS[k])}</div>
          <div class="tipo-value">${qtd}</div>
          <div class="tipo-foot">${pct}% das atividades${marca}</div>
        </div>`;
    })
    .join("");
  $("#tipo-estudo").innerHTML =
    cards +
    `<p class="muted">Total de ${total} atividade(s) em exercícios, atividades, testes e simulados. ` +
    (menos
      ? `O tipo com menos prática é <strong>${esc(SKILL_LABELS[menos])}</strong> — vale reforçá-lo no plano semanal.`
      : "Registre atividades para ver a distribuição entre os tipos de estudo.") +
    `</p>`;
}

/* --------------------------- painel de análise ------------------------ */
function renderAnalise(p) {
  const d = p.diagnostico;
  const bloco = (titulo, classe, itens) =>
    itens && itens.length
      ? `<div class="analysis-section ${classe}"><h3>${titulo}</h3><ul>${itens.map((i) => `<li>${esc(i)}</li>`).join("")}</ul></div>`
      : "";
  const previsaoMeta = d.previsao_meta;
  const metaLinha = previsaoMeta
    ? `<p class="muted">Previsão para a meta (banda ${p.perfil.meta_hsk}): <strong>${fmtData(previsaoMeta.data_estimada)}</strong> · ${previsaoMeta.palavras} palavras · ${previsaoMeta.horas} h</p>`
    : "";
  $("#analise").innerHTML =
    metaLinha +
    bloco("Pontos fortes", "fortes", d.pontos_fortes) +
    bloco("Riscos", "riscos", d.riscos) +
    bloco("Recomendações", "recs", d.recomendacoes);
}

/* --------------------------- previsão de níveis ----------------------- */
function renderPrevisao(p) {
  const linhas = p.previsao_bandas || [];
  const atual = p.bandas.atual.banda;
  const rows = linhas
    .map((b) => {
      const classe =
        b.banda === atual
          ? "primary"
          : b.banda === p.perfil.meta_hsk
            ? "good"
            : "";
      return `
        <tr>
          <td><span class="pill ${classe}">Banda ${b.banda}</span></td>
          <td>${esc(b.estagio)} · ${esc(b.cefr)}</td>
          <td class="num">${b.palavras.toLocaleString("pt-BR")}</td>
          <td class="num">${b.horas} h</td>
          <td>${b.data_estimada ? fmtData(b.data_estimada) : "—"}</td>
        </tr>`;
    })
    .join("");
  $("#previsao").innerHTML = `
    <div class="table-wrap">
      <table>
        <thead><tr><th>Nível</th><th>Estágio</th><th class="num">Palavras</th><th class="num">Horas</th><th>Estimativa</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
    <p class="muted">Escala de referência HSK 3.0. Datas calculadas com o ritmo projetado atual.</p>`;
}

/* ----------------------------- plano semanal -------------------------- */
function renderPlano(p) {
  const plano = p.plano_estudo || [];
  const total = plano.reduce((acc, x) => acc + x.minutos_semana, 0);
  const porHab = p.desempenho.por_habilidade || {};
  const prioridade = p.potencial.habilidade_prioritaria;
  const marca = (x) => {
    const d = porHab[x.habilidade];
    const partes = [];
    if (d) partes.push(`desempenho ${d.percentual}%`);
    if (prioridade && prioridade.habilidade === x.habilidade) partes.push("prioridade");
    return partes.length ? `<span class="pill ${d && d.percentual < 60 ? "bad" : ""}">${partes.join(" · ")}</span>` : `—`;
  };
  $("#plano").innerHTML = `
    <div class="table-wrap">
      <table>
        <thead><tr><th>Tipo de estudo</th><th class="num">Minutos/semana</th><th>Foco</th><th>Situação</th></tr></thead>
        <tbody>
          ${plano
            .map(
              (x) =>
                `<tr><td>${esc(x.rotulo)}</td><td class="num">${x.minutos_semana} min</td><td>${esc(x.foco)}</td><td>${marca(x)}</td></tr>`,
            )
            .join("")}
        </tbody>
      </table>
    </div>
    <p class="muted">Total: ${fmtDur(total)} por semana. O tempo é redistribuído para os tipos de estudo com pior desempenho.</p>`;
}

/* ----------------------------- atividade por mês ---------------------- */
function renderPorMes(p) {
  const meses = p.por_mes || [];
  if (!meses.length) {
    $("#por-mes").innerHTML =
      `<p class="muted">Sem registros ainda. Use “Dados de demonstração” ou registre uma sessão.</p>`;
    return;
  }
  const maxH = Math.max(...meses.map((m) => m.horas), 1);
  $("#por-mes").innerHTML = meses
    .map(
      (m) => `
        <div class="bar-row">
          <div class="bar-head"><span>${esc(fmtMes(m.mes))}</span><strong>${m.horas} h</strong></div>
          <div class="bar-track"><div class="bar-fill" style="width:${(m.horas / maxH) * 100}%"></div></div>
          <div class="bar-sub">${m.aulas} aulas · ${m.exercicios} exercícios/atividades</div>
        </div>`,
    )
    .join("");
}

/* ------------------------------- tabelas ------------------------------ */
function renderTabelas() {
  const sessoes = [...state.sessoes]
    .sort((a, b) => (b.data || "").localeCompare(a.data || ""))
    .slice(0, 8);
  $("#tabela-sessoes").innerHTML = sessoes.length
    ? `<thead><tr><th>Data</th><th>Tipo</th><th>Duração</th><th>Conteúdo</th><th class="num">Nível</th><th></th></tr></thead>
       <tbody>${sessoes
         .map(
           (s) => `<tr>
             <td>${fmtData(s.data)}</td>
             <td><span class="pill">${esc(s.tipo)}</span></td>
             <td>${fmtDur(s.duracao_min)}</td>
             <td>${esc(s.conteudo || "—")}</td>
             <td class="num">${s.banda_hsk}</td>
             <td><button class="btn btn-ghost" data-remove-sessao="${esc(s.id)}">×</button></td>
           </tr>`,
         )
         .join("")}</tbody>`
    : `<tbody><tr><td class="muted">Nenhuma sessão registrada.</td></tr></tbody>`;

  const atividades = [...state.atividades]
    .sort((a, b) => (b.data || "").localeCompare(a.data || ""))
    .slice(0, 8);
  $("#tabela-atividades").innerHTML = atividades.length
    ? `<thead><tr><th>Data</th><th>Tipo</th><th>Título</th><th class="num">Acertos</th><th class="num">%</th><th></th></tr></thead>
       <tbody>${atividades
         .map(
           (a) => `<tr>
             <td>${fmtData(a.data)}</td>
             <td><span class="pill">${esc(a.tipo)}</span></td>
             <td>${esc(a.titulo || "—")}</td>
             <td class="num">${a.acertos}/${a.itens}</td>
             <td class="num"><span class="pill ${pctClass(a.percentual)}">${a.percentual}%</span></td>
             <td><button class="btn btn-ghost" data-remove-atividade="${esc(a.id)}">×</button></td>
           </tr>`,
         )
         .join("")}</tbody>`
    : `<tbody><tr><td class="muted">Nenhuma atividade registrada.</td></tr></tbody>`;
}

/* ------------------------------- perfil ------------------------------- */
function preencherPerfil() {
  const perfil = state.perfil;
  if (!perfil) return;
  const form = $("#form-perfil");
  const set = (name, value) => {
    const el = form.elements[name];
    if (el) el.value = value ?? "";
  };
  set("nome", perfil.nome);
  set("iniciou_em", perfil.iniciou_em);
  set("meta_hsk", perfil.meta_hsk);
  set("nivel_inicial", perfil.nivel_inicial);
  set("minutos_semana", perfil.minutos_semana);
  set("horas_por_aula", perfil.horas_por_aula);
  set("palavras_conhecidas", perfil.palavras_conhecidas);
  const pot = perfil.potenciais || {};
  ["vocabulario", "audicao", "leitura", "escrita", "fala"].forEach((k) => {
    set(`pot_${k}`, pot[k] ?? "");
  });
}

/* ------------------------------ feedback ------------------------------ */
let feedbackTimer = null;
function mostrarFeedback(msg, erro = false) {
  const el = $("#form-feedback");
  el.textContent = msg;
  el.style.color = erro ? "#f87171" : "#34d399";
  clearTimeout(feedbackTimer);
  feedbackTimer = setTimeout(() => {
    el.textContent = "";
  }, 4500);
}

/* ------------------------------- eventos ------------------------------ */
function configurarFormularios() {
  const forms = {
    sessao: $("#form-sessao"),
    atividade: $("#form-atividade"),
    perfil: $("#form-perfil"),
  };
  // datas padrão
  const hoje = hojeISO();
  forms.sessao.elements.data.value = hoje;
  forms.atividade.elements.data.value = hoje;

  $$(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      $$(".tab").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      Object.entries(forms).forEach(([key, form]) => {
        form.classList.toggle("hidden", key !== tab.dataset.tab);
      });
    });
  });

  forms.sessao.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = forms.sessao.elements;
    try {
      await api("/sessoes", {
        method: "POST",
        body: JSON.stringify({
          data: f.data.value,
          tipo: f.tipo.value,
          duracao_min: Number(f.duracao_min.value),
          conteudo: f.conteudo.value.trim(),
          banda_hsk: Number(f.banda_hsk.value) || 1,
        }),
      });
      mostrarFeedback("Sessão registrada.");
      await carregarTudo();
    } catch (err) {
      mostrarFeedback(`Erro ao salvar sessão: ${err.message}`, true);
    }
  });

  forms.atividade.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = forms.atividade.elements;
    try {
      await api("/atividades", {
        method: "POST",
        body: JSON.stringify({
          data: f.data.value,
          tipo: f.tipo.value,
          habilidade: f.habilidade.value,
          titulo: f.titulo.value.trim(),
          itens: Number(f.itens.value),
          acertos: Number(f.acertos.value),
          duracao_min: Number(f.duracao_min.value),
          banda_hsk: Number(f.banda_hsk.value) || 1,
        }),
      });
      mostrarFeedback("Atividade registrada.");
      await carregarTudo();
    } catch (err) {
      mostrarFeedback(`Erro ao salvar atividade: ${err.message}`, true);
    }
  });

  forms.perfil.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = forms.perfil.elements;
    const potenciais = {};
    ["vocabulario", "audicao", "leitura", "escrita", "fala"].forEach((k) => {
      const v = f[`pot_${k}`].value;
      if (v !== "") potenciais[k] = Number(v);
    });
    try {
      await api("/perfil", {
        method: "PUT",
        body: JSON.stringify({
          nome: f.nome.value.trim() || "Estudante",
          iniciou_em: f.iniciou_em.value,
          meta_hsk: Number(f.meta_hsk.value),
          nivel_inicial: Number(f.nivel_inicial.value),
          minutos_semana: Number(f.minutos_semana.value),
          horas_por_aula: Number(f.horas_por_aula.value),
          palavras_conhecidas: Number(f.palavras_conhecidas.value) || 0,
          potenciais,
        }),
      });
      mostrarFeedback("Perfil atualizado.");
      await carregarTudo();
    } catch (err) {
      mostrarFeedback(`Erro ao salvar perfil: ${err.message}`, true);
    }
  });
}

function configurarPeriodo() {
  const botoes = $$("[data-periodo]");
  const descricao = $("#periodo-descricao");
  const textos = {
    tudo: "todos os registros desde o início dos estudos",
    365: "últimos 12 meses",
    90: "últimos 90 dias",
    30: "últimos 30 dias",
  };
  botoes.forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (btn.dataset.periodo === state.periodo) return;
      state.periodo = btn.dataset.periodo;
      botoes.forEach((b) => b.classList.toggle("active", b === btn));
      if (descricao) descricao.textContent = textos[state.periodo] || "";
      await carregarTudo();
    });
  });
}

function configurarAcoes() {
  $("#btn-demo").addEventListener("click", async () => {
    try {
      await api("/demo", { method: "POST" });
      mostrarFeedback("Dados de demonstração gerados (12 semanas).");
      await carregarTudo();
    } catch (err) {
      mostrarFeedback(`Erro ao gerar dados: ${err.message}`, true);
    }
  });

  $("#btn-reset").addEventListener("click", async () => {
    if (!window.confirm("Apagar todos os registros deste estudante?")) return;
    try {
      await api("/reset", { method: "POST" });
      mostrarFeedback("Registros apagados.");
      await carregarTudo();
    } catch (err) {
      mostrarFeedback(`Erro ao limpar: ${err.message}`, true);
    }
  });

  document.addEventListener("click", async (ev) => {
    const btnS = ev.target.closest("[data-remove-sessao]");
    if (btnS) {
      if (!window.confirm("Remover esta sessão?")) return;
      try {
        await api(`/sessoes/${btnS.dataset.removeSessao}`, {
          method: "DELETE",
        });
        mostrarFeedback("Sessão removida.");
        await carregarTudo();
      } catch (err) {
        mostrarFeedback(`Erro ao remover sessão: ${err.message}`, true);
      }
      return;
    }
    const btnA = ev.target.closest("[data-remove-atividade]");
    if (btnA) {
      if (!window.confirm("Remover esta atividade?")) return;
      try {
        await api(`/atividades/${btnA.dataset.removeAtividade}`, {
          method: "DELETE",
        });
        mostrarFeedback("Atividade removida.");
        await carregarTudo();
      } catch (err) {
        mostrarFeedback(`Erro ao remover atividade: ${err.message}`, true);
      }
    }
  });

  let resizeTimer = null;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      if (state.painel) desenharGrafico(state.painel);
    }, 120);
  });
}

/* ------------------------------- início ------------------------------- */
document.addEventListener("DOMContentLoaded", () => {
  configurarFormularios();
  configurarPeriodo();
  configurarAcoes();
  configurarTooltipGrafico();
  carregarTudo();
});
