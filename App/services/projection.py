"""
projection.py

Motor de performance de estudo (escala de referência: métricas do ensino de chinês/HSK 3.0).

Compara três curvas de horas estudadas ao longo do tempo:
1. PREVISTO   — o que deveria ter sido cumprido segundo a meta semanal do estudante.
2. PROJETADO  — o que efetivamente está sendo feito, projetado para frente
                (ajustado por desempenho em exercícios e consistência).
3. POTENCIAL MÁXIMO — o teto possível se o estudante mantivesse o ritmo máximo
                recomendado até a data-meta.

Tudo em horas de estudo e em níveis de referência (escala HSK 3.0).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Iterable

from App.config import benchmarks as bm


# --------------------------------------------------------------------------- #
# utilidades
# --------------------------------------------------------------------------- #
def _parse_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value[:10])
    return date.today()


def _interp(pontos: list[tuple[float, float]], x: float) -> float:
    """Interpolação linear (x crescente em pontos)."""
    if not pontos:
        return 0.0
    if x <= pontos[0][0]:
        return float(pontos[0][1])
    if x >= pontos[-1][0]:
        return float(pontos[-1][1])
    for (x0, y0), (x1, y1) in zip(pontos, pontos[1:]):
        if x0 <= x <= x1:
            if x1 == x0:
                return float(y1)
            t = (x - x0) / (x1 - x0)
            return float(y0 + t * (y1 - y0))
    return float(pontos[-1][1])


def _fmt_dur(minutos: float) -> str:
    minutos = int(round(minutos))
    h, m = divmod(minutos, 60)
    if h and m:
        return f"{h}h{m:02d}min"
    if h:
        return f"{h}h"
    return f"{m}min"


def _fmt_data(d: date) -> str:
    return d.strftime("%d/%m/%Y")


# --------------------------------------------------------------------------- #
# referência HSK
# --------------------------------------------------------------------------- #
def hours_para_banda(banda: int) -> float:
    """Horas cumulativas recomendadas para concluir a banda HSK informada."""
    banda = max(1, min(9, int(banda)))
    return float(bm.HSK3_LEVELS[banda - 1]["hours"])


def banda_por_horas(horas: float) -> dict[str, Any]:
    """Retorna a banda HSK correspondente a uma quantidade de horas."""
    horas = max(0.0, float(horas))
    anterior = 0
    for info in bm.HSK3_LEVELS:
        if horas < info["hours"]:
            inicio = bm.HSK3_LEVELS[anterior - 1]["hours"] if anterior > 0 else 0.0
            progresso = (horas - inicio) / (info["hours"] - inicio) * 100
            return {
                "banda": info["level"],
                "estagio": info["stage"],
                "cefr": info["cefr"],
                "horas_banda": info["hours"],
                "horas_inicio": inicio,
                "progresso": round(max(0.0, min(100.0, progresso)), 1),
            }
        anterior = info["level"]
    ultimo = bm.HSK3_LEVELS[-1]
    return {
        "banda": ultimo["level"],
        "estagio": ultimo["stage"],
        "cefr": ultimo["cefr"],
        "horas_banda": ultimo["hours"],
        "horas_inicio": ultimo["hours"],
        "progresso": 100.0,
    }


def hsk_meta(meta: int) -> dict[str, Any]:
    meta = max(1, min(9, int(meta)))
    return bm.HSK3_LEVELS[meta - 1]


# --------------------------------------------------------------------------- #
# agregação de registros
# --------------------------------------------------------------------------- #
def _sessions(uid_sessions: Iterable[dict[str, Any]], data_ref: date) -> list[dict[str, Any]]:
    """Normaliza sessões: garante `data` (date) e marca se é aula."""
    out = []
    for s in uid_sessions:
        d = _parse_date(s.get("data"))
        if d > data_ref:
            continue
        out.append({**s, "_data": d})
    out.sort(key=lambda x: x["_data"])
    return out


def _activities(uid_activities: Iterable[dict[str, Any]], data_ref: date) -> list[dict[str, Any]]:
    out = []
    for a in uid_activities:
        d = _parse_date(a.get("data"))
        if d > data_ref:
            continue
        itens = max(1, int(a.get("itens", 0) or 0))
        acertos = max(0, min(itens, int(a.get("acertos", 0) or 0)))
        out.append({**a, "_data": d, "_percentual": round(acertos / itens * 100, 1)})
    out.sort(key=lambda x: x["_data"])
    return out


def _acumulado_por_dia(
    sessions: list[dict[str, Any]],
    activities: list[dict[str, Any]],
    inicio: date,
    fim: date,
) -> dict[date, dict[str, float]]:
    """Minutos acumulados (estudo = sessões + exercícios) e por dia."""
    base = inicio - timedelta(days=1)
    mapa: dict[date, dict[str, float]] = {}
    for s in sessions:
        if s["_data"] < inicio:
            continue
        mapa.setdefault(s["_data"], {"aula": 0.0, "exercicio": 0.0})
        mapa[s["_data"]]["aula"] += float(s.get("duracao_min", 0) or 0)
    for a in activities:
        if a["_data"] < inicio:
            continue
        mapa.setdefault(a["_data"], {"aula": 0.0, "exercicio": 0.0})
        mapa[a["_data"]]["exercicio"] += float(a.get("duracao_min", 0) or 0)

    acumulado: dict[date, dict[str, float]] = {base: {"aula": 0.0, "exercicio": 0.0}}
    aula = exercicio = 0.0
    dia = inicio
    while dia <= fim:
        if dia in mapa:
            aula += mapa[dia]["aula"]
            exercicio += mapa[dia]["exercicio"]
        acumulado[dia] = {"aula": aula, "exercicio": exercicio}
        dia += timedelta(days=1)
    return acumulado


# --------------------------------------------------------------------------- #
# métricas de desempenho
# --------------------------------------------------------------------------- #
def _percentual_item(a: dict[str, Any]) -> float:
    if "_percentual" in a:
        return float(a["_percentual"])
    itens = max(1, int(a.get("itens", 0) or 0))
    acertos = max(0, int(a.get("acertos", 0) or 0))
    return round(acertos / itens * 100, 1)


def resumo_sessões_atuais(sessions: list[dict[str, Any]], activities: list[dict[str, Any]]) -> dict[str, Any]:
    total_aulas = sum(1 for s in sessions if s.get("tipo") == "aula")
    total_revisoes = sum(1 for s in sessions if s.get("tipo") == "revisao")
    total_autoestudo = sum(1 for s in sessions if s.get("tipo") == "autoestudo")
    total_simuladas = sum(1 for s in sessions if s.get("tipo") == "simulada")
    minutos_sessoes = sum(float(s.get("duracao_min", 0) or 0) for s in sessions)
    minutos_exercicios = sum(float(a.get("duracao_min", 0) or 0) for a in activities)

    por_tipo = {"exercicio": 0, "atividade": 0, "teste": 0, "simulada": 0}
    for a in activities:
        tipo = a.get("tipo", "exercicio")
        por_tipo[tipo] = por_tipo.get(tipo, 0) + 1

    habilidades: dict[str, int] = {}
    for a in activities:
        h = a.get("habilidade") or "vocabulario"
        habilidades[h] = habilidades.get(h, 0) + 1
    por_tipo_estudo = {k: habilidades.get(k, 0) for k in bm.SKILLS}
    mais_estudado = max(por_tipo_estudo, key=por_tipo_estudo.get) if any(por_tipo_estudo.values()) else None

    return {
        "aulas": total_aulas,
        "revisoes": total_revisoes,
        "autoestudo": total_autoestudo,
        "sessoes_simuladas": total_simuladas,
        "total_sessoes": len(sessions),
        "atividades": len(activities),
        "exercicios": sum(1 for a in activities if a.get("tipo") == "exercicio"),
        "atividades_abertas": sum(1 for a in activities if a.get("tipo") == "atividade"),
        "testes": sum(1 for a in activities if a.get("tipo") == "teste"),
        "simuladas": sum(1 for a in activities if a.get("tipo") == "simulada"),
        "minutos_estudo": minutos_sessoes + minutos_exercicios,
        "minutos_aula": minutos_sessoes,
        "minutos_exercicio": minutos_exercicios,
        "horas_estudo": round((minutos_sessoes + minutos_exercicios) / 60, 1),
        "horas_aula": round(minutos_sessoes / 60, 1),
        "por_tipo_estudo": por_tipo_estudo,
        "tipo_mais_estudado": mais_estudado,
        "tipo_menos_estudado": (
            min(
                [k for k, v in por_tipo_estudo.items() if v == min(por_tipo_estudo.values())],
                key=lambda k: bm.SKILL_WEIGHTS.get(k, 0),
            )
            if any(por_tipo_estudo.values())
            else None
        ),
    }


def desempenho_geral(activities: list[dict[str, Any]]) -> dict[str, Any]:
    total_itens = sum(max(0, int(a.get("itens", 0) or 0)) for a in activities)
    total_acertos = sum(max(0, int(a.get("acertos", 0) or 0)) for a in activities)
    if total_itens == 0:
        return {"percentual": 0.0, "itens": 0, "acertos": 0, "por_habilidade": {}, "por_banda": {}}

    por_habilidade: dict[str, dict[str, Any]] = {}
    por_banda: dict[int, dict[str, Any]] = {}
    for a in activities:
        itens = max(0, int(a.get("itens", 0) or 0))
        acertos = max(0, int(a.get("acertos", 0) or 0))
        if itens == 0:
            continue
        h = a.get("habilidade", "vocabulario")
        b = int(a.get("banda_hsk", 1) or 1)
        por_habilidade.setdefault(h, {"itens": 0, "acertos": 0})
        por_habilidade[h]["itens"] += itens
        por_habilidade[h]["acertos"] += acertos
        por_banda.setdefault(b, {"itens": 0, "acertos": 0})
        por_banda[b]["itens"] += itens
        por_banda[b]["acertos"] += acertos

    for grupo in (por_habilidade, por_banda):
        for chave, valores in grupo.items():
            valores["percentual"] = round(valores["acertos"] / max(1, valores["itens"]) * 100, 1)

    # tendência: média da segunda metade dos registros menos a primeira metade
    percentuais = [_percentual_item(a) for a in activities]
    tendencia = 0.0
    if len(percentuais) >= 4:
        corte = max(1, len(percentuais) // 2)
        recente = sum(percentuais[-corte:]) / corte
        anterior = sum(percentuais[:-corte]) / max(1, len(percentuais) - corte)
        tendencia = round(recente - anterior, 1)

    return {
        "percentual": round(total_acertos / total_itens * 100, 1),
        "itens": total_itens,
        "acertos": total_acertos,
        "por_habilidade": por_habilidade,
        "por_banda": {str(k): v for k, v in sorted(por_banda.items())},
        "tendencia": tendencia,
    }


def consistencia(sessions: list[dict[str, Any]], activities: list[dict[str, Any]], hoje: date) -> dict[str, Any]:
    """Dias ativos nos últimos 28 dias e sequência atual de dias ativos."""
    dias_ativos: set[date] = set()
    for item in list(sessions) + list(activities):
        dias_ativos.add(item["_data"] if "_data" in item else _parse_date(item.get("data")))

    janela = {hoje - timedelta(days=i) for i in range(28)}
    ativos_28 = len(janela & dias_ativos)

    sequencia = 0
    cursor = hoje
    while cursor in dias_ativos:
        sequencia += 1
        cursor -= timedelta(days=1)

    # melhor sequência histórica
    melhor = 0
    atual = 0
    anterior = None
    for d in sorted(dias_ativos):
        if anterior and (d - anterior).days == 1:
            atual += 1
        else:
            atual = 1
        melhor = max(melhor, atual)
        anterior = d

    return {
        "dias_ativos_28": ativos_28,
        "taxa_dias_ativos": round(ativos_28 / 28 * 100, 1),
        "sequencia_atual": sequencia,
        "melhor_sequencia": melhor,
        "total_dias_ativos": len(dias_ativos),
    }


# --------------------------------------------------------------------------- #
# projeção principal
# --------------------------------------------------------------------------- #
def _curvas_diarias(
    inicio: date,
    hoje: date,
    meta: dict[str, Any],
    perfil: dict[str, Any],
    sessions: list[dict[str, Any]],
    activities: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Constrói as séries diárias de horas equivalentes:
      - previsto: linear até a meta (horas_meta) no prazo planejado.
      - projetado: realizado até hoje + projeção futura ajustada.
      - potencial: teto com o ritmo máximo recomendado.
    """
    horas_meta = float(meta["hours"])
    horas_iniciais = hours_para_banda(perfil.get("nivel_inicial", 0)) if perfil.get("nivel_inicial", 0) > 0 else 0.0
    horas_restantes_meta = max(1.0, horas_meta - horas_iniciais)

    # prazo planejado: horas restantes / ritmo semanal previsto
    # (contando a partir do nível inicial, pois horas_iniciais já foram cumpridas)
    meta_min_semana = max(30.0, float(perfil.get("minutos_semana", 180)))
    semanas_planejadas = horas_restantes_meta * 60 / meta_min_semana
    prazo_dias = max(1, int(round(semanas_planejadas * 7)))
    data_meta = inicio + timedelta(days=prazo_dias)
    ritmo_previsto_h = meta_min_semana / 60 / 7  # horas/dia

    acumulado = _acumulado_por_dia(sessions, activities, inicio, hoje)
    realizado_hoje = (
        acumulado[hoje]["aula"] + acumulado[hoje]["exercicio"]
    ) / 60

    # ritmo real observado (média desde o início)
    dias_decorridos = max(1, (hoje - inicio).days + 1)
    ritmo_observado = realizado_hoje / dias_decorridos

    # fator de desempenho: acertos ajustam a velocidade de progresso
    desempenho = desempenho_geral(activities)
    if desempenho["itens"] > 0:
        fator_desempenho = max(0.5, min(1.15, desempenho["percentual"] / 75.0))
        if desempenho["tendencia"] < -5:
            fator_desempenho *= 0.95
    else:
        fator_desempenho = 1.0

    # projeção: se ritmo observado for muito baixo, aplica curva de risco
    if ritmo_previsto_h > 0:
        razao = ritmo_observado / ritmo_previsto_h
    else:
        razao = 1.0
    if razao < bm.RISK_FACTOR:
        fator_risco = max(0.35, razao / bm.RISK_FACTOR) * (1 - bm.RETENTION_RISK)
    else:
        fator_risco = 1.0
    fator_aceleracao = min(bm.MAX_ACCELERATION, 1.0 + max(0.0, razao - 1.0) * 0.4)
    ritmo_projetado = ritmo_observado * fator_desempenho * fator_risco * fator_aceleracao
    if razao <= 0:
        ritmo_projetado = 0.0

    # ritmo máximo (teto de potencial): até 1.5x a meta semanal de estudo,
    # limitado ao teto de 0.15h por dia acima do previsto
    meta_max_semana = max(meta_min_semana * 1.5, meta_min_semana + 90)
    ritmo_maximo = max(ritmo_previsto_h, meta_max_semana / 60 / 7)
    ritmo_maximo = max(ritmo_maximo, min(ritmo_projetado * 1.2, meta_max_semana / 60 / 7))

    # datas
    # horizonte: pelo menos até a meta planejada e até 2 anos; se a projeção
    # estourar a meta, estende para comportar a data projetada
    horizonte_max = max(data_meta + timedelta(days=60), hoje + timedelta(days=730))
    if ritmo_projetado > 0:
        dias_proj = (horas_meta - realizado_hoje) / ritmo_projetado
        data_projetada = hoje + timedelta(days=max(0, int(round(dias_proj))))
        horizonte_max = max(horizonte_max, data_projetada + timedelta(days=120))
    else:
        data_projetada = None

    horizonte_max = min(horizonte_max, hoje + timedelta(days=365 * 8))

    # séries semanais (para o gráfico)
    pontos_previsto: list[dict[str, Any]] = []
    pontos_projetado: list[dict[str, Any]] = []
    pontos_potencial: list[dict[str, Any]] = []

    def cap(v: float) -> float:
        return round(min(v, horas_meta), 1)

    dia = inicio
    passo = timedelta(days=7)
    while dia <= horizonte_max:
        # previsto
        prev = horas_iniciais + max(0, (dia - inicio).days) * ritmo_previsto_h
        pontos_previsto.append({"data": dia.isoformat(), "horas": cap(prev)})

        # projetado
        if dia <= hoje:
            proj = horas_iniciais + acumulado[dia]["aula"] / 60 + acumulado[dia]["exercicio"] / 60
        else:
            proj = realizado_hoje + horas_iniciais + (dia - hoje).days * ritmo_projetado
        pontos_projetado.append({"data": dia.isoformat(), "horas": cap(proj)})

        # potencial máximo
        if dia <= hoje:
            pot = horas_iniciais + acumulado[dia]["aula"] / 60 + acumulado[dia]["exercicio"] / 60
        else:
            pot = horas_iniciais + realizado_hoje + (dia - hoje).days * ritmo_maximo
        pontos_potencial.append({"data": dia.isoformat(), "horas": cap(pot)})
        dia += passo

    return {
        "inicio": inicio,
        "hoje": hoje,
        "data_meta": data_meta,
        "data_projetada": data_projetada,
        "horizonte": horizonte_max,
        "horas_meta": horas_meta,
        "horas_iniciais": horas_iniciais,
        "horas_restantes_meta": horas_restantes_meta,
        "realizado_hoje": round(realizado_hoje + horas_iniciais, 2),
        "ritmo_previsto_h": round(ritmo_previsto_h, 3),
        "ritmo_observado_h": round(ritmo_observado, 3),
        "ritmo_projetado_h": round(ritmo_projetado, 3),
        "ritmo_maximo_h": round(ritmo_maximo, 3),
        "fator_desempenho": round(fator_desempenho, 3),
        "fator_risco": round(fator_risco, 3),
        "fator_aceleracao": round(fator_aceleracao, 3),
        "desempenho_percentual": desempenho["percentual"],
        "series": {
            "previsto": pontos_previsto,
            "projetado": pontos_projetado,
            "potencial": pontos_potencial,
        },
        "ritmos": {
            "previsto_semana_min": round(meta_min_semana, 0),
            "observado_semana_min": round(ritmo_observado * 7 * 60, 0),
            "projetado_semana_min": round(ritmo_projetado * 7 * 60, 0),
            "maximo_semana_min": round(ritmo_maximo * 7 * 60, 0),
        },
        "acumulado": acumulado,
    }


def _previsao_bandas(
    hoje: date,
    projecao: dict[str, Any],
    meta: dict[str, Any],
) -> list[dict[str, Any]]:
    """Datas estimadas para atingir cada banda HSK (com base no ritmo projetado)."""
    saida = []
    for info in bm.HSK3_LEVELS:
        if info["level"] < meta["level"]:
            continue
        horas = float(info["hours"])
        if projecao["ritmo_projetado_h"] > 0:
            dias = (horas - projecao["realizado_hoje"]) / projecao["ritmo_projetado_h"]
            data_est = hoje + timedelta(days=max(0, int(round(dias))))
        else:
            data_est = None
        saida.append(
            {
                "banda": info["level"],
                "estagio": info["stage"],
                "cefr": info["cefr"],
                "palavras": info["words"],
                "horas": info["hours"],
                "data_estimada": data_est.isoformat() if data_est else None,
            }
        )
    return saida


def _potencial_maximo(
    hoje: date,
    projecao: dict[str, Any],
    meta: dict[str, Any],
    perfil: dict[str, Any],
    desempenho: dict[str, Any],
    consist: dict[str, Any],
) -> dict[str, Any]:
    """Estimativa do teto de desenvolvimento (em nível de referência e por tipo de estudo)."""
    # 1) potencial por tempo: quanto daria se mantivesse o ritmo máximo
    ritmo_max = projecao["ritmo_maximo_h"]
    prazo_dias = max(1, (projecao["data_meta"] - hoje).days)
    horas_potenciais_meta = projecao["realizado_hoje"] + ritmo_max * prazo_dias
    banda_potencial = banda_por_horas(horas_potenciais_meta)

    # 2) teto por horas totais HSK 9 / FSI
    teto_horas = float(bm.HSK3_LEVELS[-1]["hours"])

    # 3) potencial por habilidade: mistura da nota informada com o desempenho real
    pesos_por_habilidade = bm.SKILL_WEIGHTS
    por_habilidade = desempenho.get("por_habilidade", {})
    habilidades = []
    for skill in bm.SKILLS:
        informado = perfil.get("potenciais", {}).get(skill)
        desempenho_skill = por_habilidade.get(skill, {}).get("percentual")
        if informado is not None:
            base = float(informado)
        elif desempenho_skill is not None:
            base = float(desempenho_skill)
        else:
            base = 50.0
        if desempenho_skill is not None:
            # o potencial máximo não pode ser muito maior do que o desempenho real
            base = min(base, max(desempenho_skill + 25, 40.0))
        # consistência também limita o potencial realizado
        if consist["taxa_dias_ativos"] < 40:
            base *= 0.9
        habilidades.append(
            {
                "habilidade": skill,
                "rotulo": bm.SKILL_LABELS[skill],
                "potencial": round(max(0.0, min(100.0, base)), 1),
                "desempenho": round(float(desempenho_skill), 1) if desempenho_skill is not None else None,
                "peso": round(pesos_por_habilidade[skill], 2),
                "lacuna": round(
                    max(0.0, base - (float(desempenho_skill) if desempenho_skill is not None else base)),
                    1,
                ),
            }
        )
    media_habilidades = sum(h["potencial"] for h in habilidades) / max(1, len(habilidades))

    # lacuna ponderada: quanto do teto ainda falta, ponderado pelo peso de cada
    # tipo de estudo (prioriza o que mais impacta o resultado)
    soma_pesos = sum(h["peso"] for h in habilidades) or 1.0
    lacuna_ponderada = sum(h["lacuna"] * h["peso"] for h in habilidades) / soma_pesos
    com_desempenho = [h for h in habilidades if h["desempenho"] is not None]
    habilidade_prioritaria = (
        min(com_desempenho, key=lambda h: (h["desempenho"], -h["peso"])) if com_desempenho else None
    )

    return {
        "banda_hsk": banda_potencial["banda"],
        "nivel": banda_potencial["banda"],
        "estagio": banda_potencial["estagio"],
        "cefr": banda_potencial["cefr"],
        "horas_potenciais_ate_meta": round(horas_potenciais_meta, 1),
        "horas_teto_hsk9": teto_horas,
        "horas_fsi_categoria_iv": bm.FSI_CATEGORY_IV_HOURS,
        "media_habilidades": round(media_habilidades, 1),
        "lacuna_ponderada": round(lacuna_ponderada, 1),
        "habilidade_prioritaria": (
            {
                "habilidade": habilidade_prioritaria["habilidade"],
                "rotulo": habilidade_prioritaria["rotulo"],
                "desempenho": habilidade_prioritaria["desempenho"],
            }
            if habilidade_prioritaria
            else None
        ),
        "habilidades": habilidades,
        "observacao": (
            "Teto de desenvolvimento: considera o ritmo máximo recomendado até a data-meta e "
            "o maior desempenho já observado em cada tipo de estudo. É uma estimativa, não uma garantia."
        ),
    }


def _diagnostico(
    projecao: dict[str, Any],
    meta: dict[str, Any],
    desempenho: dict[str, Any],
    consist: dict[str, Any],
    resumo: dict[str, Any],
    previsao: list[dict[str, Any]],
) -> dict[str, Any]:
    """Gera status, pontos fortes, riscos e recomendações acionáveis."""
    fortes: list[str] = []
    riscos: list[str] = []
    recomendacoes: list[str] = []

    razao_ritmo = (
        projecao["ritmo_observado_h"] / projecao["ritmo_previsto_h"]
        if projecao["ritmo_previsto_h"] > 0
        else 0
    )
    if razao_ritmo >= 1.0:
        status = "adiantado"
        rotulo = "Adiantado em relação ao previsto"
        fortes.append(
            f"Ritmo atual ({_fmt_dur(projecao['ritmos']['observado_semana_min'])}/semana) "
            f"está acima da meta ({_fmt_dur(projecao['ritmos']['previsto_semana_min'])}/semana)."
        )
    elif razao_ritmo >= bm.RISK_FACTOR:
        status = "em_dia"
        rotulo = "Em dia com o previsto"
    elif razao_ritmo >= 0.4:
        status = "atrasado"
        rotulo = "Atrasado em relação ao previsto"
        recomendacoes.append(
            f"Aumente o estudo semanal para {_fmt_dur(projecao['ritmos']['previsto_semana_min'])} "
            "para voltar à curva prevista."
        )
    else:
        status = "risco"
        rotulo = "Em risco: ritmo muito abaixo do previsto"
        riscos.append("O ritmo atual está abaixo da metade do previsto; há risco de estagnação.")
        recomendacoes.append(
            f"Replaneje a rotina para pelo menos {_fmt_dur(max(60, projecao['ritmos']['previsto_semana_min'] * 0.6))}/semana."
        )

    if projecao["data_projetada"] and projecao["data_projetada"] > projecao["data_meta"]:
        atraso = (projecao["data_projetada"] - projecao["data_meta"]).days
        if status in ("em_dia", "adiantado"):
            status = "atrasado"
            rotulo = "Atrasado em relação ao previsto"
        riscos.append(
            f"No ritmo projetado, o nível-alvo (banda {meta['level']}) chega em "
            f"{_fmt_data(projecao['data_projetada'])} — {atraso} dias depois do previsto "
            f"({_fmt_data(projecao['data_meta'])})."
        )
        recomendacoes.append(
            f"Faltam {_fmt_dur(max(0, projecao['ritmos']['previsto_semana_min'] - projecao['ritmos']['observado_semana_min']))}"
            "/semana para cumprir a meta no prazo planejado."
        )
    elif projecao["data_projetada"] and projecao["data_projetada"] < projecao["data_meta"]:
        adiantamento = (projecao["data_meta"] - projecao["data_projetada"]).days
        previsao_meta_local = next((p for p in previsao if p["banda"] == meta["level"]), None)
        data_txt = (
            _fmt_data(projecao["data_projetada"])
            if previsao_meta_local and previsao_meta_local.get("data_estimada")
            else ""
        )
        fortes.append(
            f"No ritmo projetado, o nível-alvo (banda {meta['level']}) chega em "
            f"{data_txt or _fmt_data(projecao['data_projetada'])} — {adiantamento} dias antes da data-meta "
            f"({_fmt_data(projecao['data_meta'])})."
        )

    if desempenho["itens"] > 0:
        if desempenho["percentual"] >= 80:
            fortes.append(f"Desempenho médio de {desempenho['percentual']}% em exercícios.")
        elif desempenho["percentual"] < 60:
            riscos.append(
                f"Desempenho médio de {desempenho['percentual']}% em exercícios — abaixo do mínimo recomendado (60%)."
            )
            recomendacoes.append("Refaça os tópicos com erro e reduza a banda até dominar 70%+.")
        if desempenho["tendencia"] <= -5:
            riscos.append(f"Tendência de queda de {abs(desempenho['tendencia'])} pontos percentuais.")
            recomendacoes.append("Faça uma revisão geral das últimas lições antes de avançar.")
        elif desempenho["tendencia"] >= 5:
            fortes.append(f"Tendência de melhora de +{desempenho['tendencia']} pontos percentuais.")

        por_hab = desempenho["por_habilidade"]
        fracas = [k for k, v in por_hab.items() if v["percentual"] < 60]
        if fracas:
            nomes = ", ".join(bm.SKILL_LABELS.get(k, k) for k in fracas)
            riscos.append(f"Tipos de estudo com desempenho abaixo de 60%: {nomes}.")
            recomendacoes.append(f"Reforce {nomes} com exercícios direcionados.")
        if por_hab:
            fraca = min(por_hab, key=lambda k: por_hab[k]["percentual"])
            fortes.append(
                f"Tipo de estudo mais fraco: {bm.SKILL_LABELS.get(fraca, fraca)} "
                f"({por_hab[fraca]['percentual']}%)."
            )
        fortes_hab = [k for k, v in por_hab.items() if v["percentual"] >= 80]
        if fortes_hab:
            fortes.append(
                "Melhor desempenho em: "
                + ", ".join(bm.SKILL_LABELS.get(k, k) for k in fortes_hab)
                + "."
            )
    else:
        recomendacoes.append("Registre exercícios para que o desempenho ajuste a projeção.")

    if consist["taxa_dias_ativos"] >= 60:
        fortes.append(f"Consistência de {consist['taxa_dias_ativos']}% de dias ativos (28 dias).")
    elif consist["taxa_dias_ativos"] < 30:
        riscos.append(f"Baixa consistência: apenas {consist['taxa_dias_ativos']}% de dias ativos nos últimos 28 dias.")
        recomendacoes.append("Estude em sessões curtas e diárias (25-40 min) para construir hábito.")
    if consist["sequencia_atual"] >= 5:
        fortes.append(f"Sequência ativa de {consist['sequencia_atual']} dias seguidos.")

    if resumo["aulas"] == 0 and resumo["atividades"] == 0:
        recomendacoes.append("Comece registrando sua primeira aula ou sessão de estudo.")

    if not recomendacoes:
        recomendacoes.append("Mantenha o ritmo atual e registre exercícios regularmente.")
        recomendacoes.append("Agende uma simulação para validar o nível estimado.")

    if consist["total_dias_ativos"] == 0:
        recomendacoes.append("Registre seu primeiro dia de estudo para começar a acompanhar o ritmo.")

    previsao_meta = next((p for p in previsao if p["banda"] == meta["level"]), None)
    return {
        "status": status,
        "rotulo": rotulo,
        "pontos_fortes": fortes,
        "riscos": riscos,
        "recomendacoes": recomendacoes,
        "previsao_meta": previsao_meta,
        "razao_ritmo": round(razao_ritmo, 2),
    }


def _plano_estudo(
    meta: dict[str, Any],
    projecao: dict[str, Any],
    desempenho: dict[str, Any],
    consist: dict[str, Any],
) -> list[dict[str, Any]]:
    """Plano semanal sugerido: mais tempo nos tipos de estudo com pior desempenho."""
    por_hab = desempenho.get("por_habilidade", {})
    pesos = dict(bm.SKILL_WEIGHTS)
    for skill in bm.SKILLS:
        if skill in por_hab and por_hab[skill]["percentual"] < 60:
            pesos[skill] *= 1.3
    soma = sum(pesos.values())
    base = projecao["ritmos"]["previsto_semana_min"]
    plano = []
    for skill in bm.SKILLS:
        minutos = round(base * pesos[skill] / soma / 5) * 5
        plano.append(
            {
                "habilidade": skill,
                "rotulo": bm.SKILL_LABELS[skill],
                "minutos_semana": int(minutos),
                "foco": "revisão" if consist["taxa_dias_ativos"] < 40 and skill == "vocabulario" else "prática",
            }
        )
    return plano


def _marcos_concluidos(
    sessions: list[dict[str, Any]], activities: list[dict[str, Any]]
) -> dict[str, Any]:
    """Quantidade de aulas/atividades por banda HSK e por mês."""
    por_banda: dict[str, dict[str, int]] = {}
    for s in sessions:
        b = str(int(s.get("banda_hsk", 1) or 1))
        por_banda.setdefault(b, {"aulas": 0, "atividades": 0})
        por_banda[b]["aulas"] += 1
    for a in activities:
        b = str(int(a.get("banda_hsk", 1) or 1))
        por_banda.setdefault(b, {"aulas": 0, "atividades": 0})
        por_banda[b]["atividades"] += 1
    return dict(sorted(por_banda.items(), key=lambda kv: int(kv[0])))


def _por_mes(sessions: list[dict[str, Any]], activities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    mapa: dict[str, dict[str, float]] = {}
    for s in sessions:
        chave = s["_data"].strftime("%Y-%m")
        mapa.setdefault(chave, {"aulas": 0, "exercicios": 0, "minutos": 0.0})
        mapa[chave]["aulas"] += 1
        mapa[chave]["minutos"] += float(s.get("duracao_min", 0) or 0)
    for a in activities:
        chave = a["_data"].strftime("%Y-%m")
        mapa.setdefault(chave, {"aulas": 0, "exercicios": 0, "minutos": 0.0})
        mapa[chave]["exercicios"] += 1
        mapa[chave]["minutos"] += float(a.get("duracao_min", 0) or 0)
    return [
        {
            "mes": k,
            "aulas": int(v["aulas"]),
            "exercicios": int(v["exercicios"]),
            "horas": round(v["minutos"] / 60, 1),
        }
        for k, v in sorted(mapa.items())
    ]


def _desempenho_semana(
    sessions: list[dict[str, Any]], activities: list[dict[str, Any]], hoje: date
) -> dict[str, Any]:
    """Atividade dos últimos 7 dias e comparação com a meta semanal."""
    inicio_semana = hoje - timedelta(days=6)
    mins = 0.0
    for s in sessions:
        if inicio_semana <= s["_data"] <= hoje:
            mins += float(s.get("duracao_min", 0) or 0)
    for a in activities:
        if inicio_semana <= a["_data"] <= hoje:
            mins += float(a.get("duracao_min", 0) or 0)
    return {"minutos": round(mins, 0), "inicio": inicio_semana.isoformat(), "fim": hoje.isoformat()}


# --------------------------------------------------------------------------- #
# API pública do motor
# --------------------------------------------------------------------------- #
def gerar_painel(
    perfil: dict[str, Any],
    sessions_raw: list[dict[str, Any]],
    activities_raw: list[dict[str, Any]],
    hoje: date | None = None,
) -> dict[str, Any]:
    """Monta todo o painel de análise e projeção para um estudante."""
    hoje = hoje or date.today()
    inicio = _parse_date(perfil.get("iniciou_em"))
    if inicio > hoje:
        inicio = hoje
    meta = hsk_meta(perfil.get("meta_hsk", 4))

    sessions = _sessions(sessions_raw, hoje)
    activities = _activities(activities_raw, hoje)

    resumo = resumo_sessões_atuais(sessions, activities)
    desempenho = desempenho_geral(activities)
    consist = consistencia(sessions, activities, hoje)

    projecao = _curvas_diarias(inicio, hoje, meta, perfil, sessions, activities)
    previsao = _previsao_bandas(hoje, projecao, meta)
    potencial = _potencial_maximo(hoje, projecao, meta, perfil, desempenho, consist)
    diagnostico = _diagnostico(projecao, meta, desempenho, consist, resumo, previsao)
    plano = _plano_estudo(meta, projecao, desempenho, consist)

    banda_atual = banda_por_horas(projecao["realizado_hoje"])
    banda_prevista = banda_por_horas(
        projecao["horas_iniciais"] + projecao["ritmo_previsto_h"] * max(0, (hoje - inicio).days)
    )
    banda_projetada_meta = banda_por_horas(
        projecao["realizado_hoje"]
        + projecao["ritmo_projetado_h"] * max(0, (projecao["data_meta"] - hoje).days)
    )

    semana = _desempenho_semana(sessions, activities, hoje)

    # remove objetos date não serializáveis antes de retornar
    series = projecao.pop("series")
    acumulado = projecao.pop("acumulado")

    painel = {
        "gerado_em": hoje.isoformat(),
        "perfil": {
            "nome": perfil.get("nome", "Estudante"),
            "iniciou_em": inicio.isoformat(),
            "meta_hsk": meta["level"],
            "meta_estagio": meta["stage"],
            "meta_cefr": meta["cefr"],
            "meta_palavras": meta["words"],
            "meta_horas": meta["hours"],
            "meta_minutos_semana": perfil.get("minutos_semana", 180),
            "nivel_inicial": perfil.get("nivel_inicial", 0),
            "potenciais": perfil.get("potenciais", {}),
        },
        "resumo": {
            **resumo,
            "dias_decorridos": max(1, (hoje - inicio).days + 1),
            "palavras_conhecidas": perfil.get("palavras_conhecidas", 0),
            "percentual_vocabulario": round(
                min(100.0, (perfil.get("palavras_conhecidas", 0) or 0) / max(1, meta["words"]) * 100), 1
            ),
            "semana_atual_minutos": semana["minutos"],
            "meta_semana_minutos": perfil.get("minutos_semana", 180),
            "cumprimento_semana": round(
                min(100.0, semana["minutos"] / max(1, perfil.get("minutos_semana", 180)) * 100), 1
            ),
        },
        "bandas": {
            "atual": banda_atual,
            "prevista": banda_prevista,
            "projetada_na_meta": banda_projetada_meta,
            "potencial": {
                "banda": potencial["banda_hsk"],
                "estagio": potencial["estagio"],
                "cefr": potencial["cefr"],
            },
        },
        "projecao": {
            **projecao,
            "data_meta": projecao["data_meta"].isoformat(),
            "data_projetada": projecao["data_projetada"].isoformat() if projecao["data_projetada"] else None,
            "inicio": inicio.isoformat(),
            "hoje": hoje.isoformat(),
            "horizonte": projecao["horizonte"].isoformat(),
            "realizado_hoje": projecao["realizado_hoje"],
            "series": series,
            "dias_restantes_meta": max(0, (projecao["data_meta"] - hoje).days),
            "dias_atraso_projetado": (
                (projecao["data_projetada"] - projecao["data_meta"]).days
                if projecao["data_projetada"]
                else None
            ),
            "percentual_meta": round(
                min(100.0, projecao["realizado_hoje"] / max(1.0, projecao["horas_meta"]) * 100), 1
            ),
            "percentual_previsto": round(
                min(
                    100.0,
                    (
                        projecao["horas_iniciais"]
                        + projecao["ritmo_previsto_h"] * max(0, (hoje - inicio).days)
                    )
                    / max(1.0, projecao["horas_meta"])
                    * 100,
                ),
                1,
            ),
            "palavras_projetadas": {
                "hoje": _palavras_por_horas(projecao["realizado_hoje"]),
                "previsto_hoje": _palavras_por_horas(
                    projecao["horas_iniciais"]
                    + projecao["ritmo_previsto_h"] * max(0, (hoje - inicio).days)
                ),
                "potencial_na_meta": _palavras_por_horas(potencial["horas_potenciais_ate_meta"]),
            },
        },
        "desempenho": desempenho,
        "consistencia": consist,
        "potencial": potencial,
        "diagnostico": diagnostico,
        "previsao_bandas": previsao,
        "plano_estudo": plano,
        "por_banda": _marcos_concluidos(sessions, activities),
        "por_mes": _por_mes(sessions, activities),
        "referencia": {
            "sistema": "Escala de referência HSK 3.0 (9 bandas, 3 estágios)",
            "palavras_totais": bm.TOTAL_WORDS,
            "horas_hsk9": bm.TOTAL_HOURS_HSK9,
            "horas_fsi_categoria_iv": bm.FSI_CATEGORY_IV_HOURS,
            "niveis": bm.HSK3_LEVELS,
            "fontes": [
                "HSK 3.0 (2021): 9 bandas, 11.092 palavras, 3.000 caracteres, 572 estruturas gramaticais",
                "FSI Categoria IV: mandarim ~2.200 horas para proficiência avançada",
                "HSK 2 (2.0): projetado para 80-120 horas de estudo (Confucius Institute)",
            ],
        },
        "_acumulado_dias": len(acumulado),
    }
    return painel


def _palavras_por_horas(horas: float) -> int:
    """Interpola o vocabulário acumulado (HSK 3.0) para um total de horas."""
    pontos = [(0.0, 0.0)] + [(float(n["hours"]), float(n["words"])) for n in bm.HSK3_LEVELS]
    return int(round(_interp(pontos, max(0.0, horas))))


def progresso_vocabulario(
    perfil: dict[str, Any],
    sessions: list[dict[str, Any]],
    activities: list[dict[str, Any]],
    hoje: date | None = None,
) -> dict[str, Any]:
    """Compara palavras conhecidas (informadas) com o previsto pelo tempo estudado."""
    hoje = hoje or date.today()
    inicio = _parse_date(perfil.get("iniciou_em"))
    meta = hsk_meta(perfil.get("meta_hsk", 4))
    s = _sessions(sessions, hoje)
    a = _activities(activities, hoje)
    acumulado = _acumulado_por_dia(s, a, inicio, hoje)
    horas = (acumulado[hoje]["aula"] + acumulado[hoje]["exercicio"]) / 60
    previsto = _palavras_por_horas(horas)
    conhecidas = int(perfil.get("palavras_conhecidas", 0) or 0)
    return {
        "conhecidas": conhecidas,
        "previstas_por_horas": previsto,
        "diferenca": conhecidas - previsto,
        "meta": meta["words"],
        "percentual_meta": round(min(100.0, conhecidas / max(1, meta["words"]) * 100), 1),
        "horas_estudadas": round(horas, 1),
        "status": (
            "acima_do_previsto"
            if conhecidas > previsto * 1.1
            else "abaixo_do_previsto"
            if conhecidas < previsto * 0.9
            else "dentro_do_previsto"
        ),
    }
