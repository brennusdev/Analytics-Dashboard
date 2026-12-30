"""
main.py

Ponto de entrada da aplicação (FastAPI).
Dashboard de PERFORMANCE DE ESTUDO (aulas, atividades, exercícios, desempenho
e projeções). As métricas do ensino de chinês (HSK 3.0) são usadas como escala
de referência — o projeto não é um app para estudar mandarim.

Serve a API REST em /api e o dashboard web em /.
"""

from __future__ import annotations

import copy
import csv
import io
import json
import os
import threading
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from App.models.learning import ActivityIn, LearnerProfile, SessionIn, WordAssessmentIn
from App.services import projection
from App.services.storage import Store

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
DEFAULT_UID = "default"

app = FastAPI(
    title="Analytics Dashboard — Performance de Estudo",
    description=(
        "Dashboard de performance de estudo: aulas, atividades, exercícios, "
        "desempenho e projeções (previsto x projetado x potencial máximo) "
        "usando as métricas do ensino de chinês (HSK 3.0) como escala de referência."
    ),
    version="2.0.0",
)

def _origens_permitidas() -> list[str]:
    """Origens do CORS: CORS_ORIGINS (lista separada por vírgula) ou *."""
    bruto = os.environ.get("CORS_ORIGINS", "*").strip()
    if bruto == "*" or not bruto:
        return ["*"]
    return [item.strip() for item in bruto.split(",") if item.strip()]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_origens_permitidas(),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = Store()

# Janelas de período suportadas pelo painel (dias). "tudo" usa o início dos estudos.
PERIODOS_DIAS = {"30": 30, "90": 90, "365": 365}


def _inicio_janela(uid: str, periodo: str | None) -> date | None:
    """Data de corte para o período pedido (None = desde o início)."""
    if not periodo:
        return None
    if periodo in PERIODOS_DIAS:
        return date.today() - timedelta(days=PERIODOS_DIAS[periodo] - 1)
    if periodo == "tudo":
        return None
    raise HTTPException(
        status_code=422,
        detail="Período inválido. Use 30, 90, 365 ou tudo.",
    )


def _filtrar_por_periodo(
    sessoes: list[dict[str, Any]], atividades: list[dict[str, Any]], inicio: date | None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if inicio is None:
        return sessoes, atividades
    corte = inicio.isoformat()
    return (
        [s for s in sessoes if str(s.get("data", ""))[:10] >= corte],
        [a for a in atividades if str(a.get("data", ""))[:10] >= corte],
    )

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _uid(uid: str | None) -> str:
    return uid or DEFAULT_UID


# --------------------------------------------------------------------------- #
# cache leve do painel (invalida a cada escrita)
# --------------------------------------------------------------------------- #
_cache_paineis: dict[tuple[str, str, str | None, str], tuple[int, dict[str, Any]]] = {}
_cache_lock = threading.Lock()


def _invalidar_cache(uid: str | None = None) -> None:
    with _cache_lock:
        if uid is None:
            _cache_paineis.clear()
        else:
            for chave in [k for k in _cache_paineis if k[1] == uid]:
                _cache_paineis.pop(chave, None)


def _versao_dados(uid: str) -> int:
    return store.count_sessions(uid) + store.count_activities(uid)


def _perfil_ou_padrao(uid: str) -> dict[str, Any]:
    perfil = store.get_profile(uid)
    if perfil is None:
        perfil = LearnerProfile().model_dump(mode="json")
    return perfil


def _painel(
    uid: str, quando: date | None = None, periodo: str | None = None
) -> dict[str, Any]:
    # a chave inclui o caminho do banco para que trocar de Store (testes,
    # restaurações) nunca devolva um painel antigo de outro banco.
    chave = (str(store.path), uid, quando.isoformat() if quando else None, periodo or "tudo")
    versao = _versao_dados(uid) + (store.has_profile(uid) and 1 or 0)
    with _cache_lock:
        acerto = _cache_paineis.get(chave)
        if acerto and acerto[0] == versao:
            return copy.deepcopy(acerto[1])
    sessoes = store.list_sessions(uid)
    atividades = store.list_activities(uid)
    inicio = _inicio_janela(uid, periodo)
    if inicio is not None:
        sessoes, atividades = _filtrar_por_periodo(sessoes, atividades, inicio)
    painel = projection.gerar_painel(
        _perfil_ou_padrao(uid), sessoes, atividades, quando
    )
    painel["_periodo"] = periodo or "tudo"
    painel["_janela_inicio"] = inicio.isoformat() if inicio else None
    with _cache_lock:
        _cache_paineis[chave] = (versao, copy.deepcopy(painel))
    return painel


# --------------------------------------------------------------------------- #
# rotas: dashboard e referência
# --------------------------------------------------------------------------- #
@app.get("/", include_in_schema=False)
def index():
    arquivo = STATIC_DIR / "index.html"
    if not arquivo.exists():
        return JSONResponse({"message": "Dashboard não encontrado."}, status_code=404)
    return FileResponse(arquivo)


@app.get("/api/health")
def health():
    return {"status": "ok", "banco": store.estatisticas()}


@app.get("/api/referencia")
def referencia():
    """Escala de referência (métricas do ensino de chinês) usada nas projeções."""
    from App.config import benchmarks as bm

    return {
        "sistema": "Escala de referência HSK 3.0 (9 bandas, 3 estágios)",
        "palavras_totais": bm.TOTAL_WORDS,
        "horas_hsk9": bm.TOTAL_HOURS_HSK9,
        "horas_fsi_categoria_iv": bm.FSI_CATEGORY_IV_HOURS,
        "niveis": bm.HSK3_LEVELS,
        "tipos_de_estudo": bm.SKILL_LABELS,
        "pesos_tipos": bm.SKILL_WEIGHTS,
    }


# --------------------------------------------------------------------------- #
# rotas: perfil
# --------------------------------------------------------------------------- #
@app.get("/api/perfil")
def get_perfil(uid: str = Query(DEFAULT_UID)):
    return _perfil_ou_padrao(_uid(uid))


@app.put("/api/perfil")
def put_perfil(perfil: LearnerProfile, uid: str = Query(DEFAULT_UID)):
    dados = perfil.model_dump(mode="json")
    store.save_profile(_uid(uid), dados)
    _invalidar_cache(_uid(uid))
    return dados


@app.patch("/api/perfil")
def patch_perfil(alteracoes: dict[str, Any], uid: str = Query(DEFAULT_UID)):
    """Atualiza apenas os campos enviados do perfil (valida o resultado)."""
    uid = _uid(uid)
    atual = _perfil_ou_padrao(uid)
    atual.update(alteracoes or {})
    try:
        validado = LearnerProfile(**atual).model_dump(mode="json")
    except Exception as exc:  # validação Pydantic
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    store.save_profile(uid, validado)
    _invalidar_cache(uid)
    return validado


@app.post("/api/perfil/vocabulario")
def registrar_vocabulario(avaliacao: WordAssessmentIn, uid: str = Query(DEFAULT_UID)):
    uid = _uid(uid)
    perfil = _perfil_ou_padrao(uid)
    perfil["palavras_conhecidas"] = avaliacao.palavras_conhecidas
    perfil["data_avaliacao"] = (avaliacao.data or date.today()).isoformat()
    store.save_profile(uid, perfil)
    _invalidar_cache(uid)
    return projection.progresso_vocabulario(
        perfil, store.list_sessions(uid), store.list_activities(uid)
    )


@app.get("/api/vocabulario")
def get_vocabulario(uid: str = Query(DEFAULT_UID)):
    uid = _uid(uid)
    return projection.progresso_vocabulario(
        _perfil_ou_padrao(uid), store.list_sessions(uid), store.list_activities(uid)
    )


# --------------------------------------------------------------------------- #
# rotas: sessões (aulas, revisões, autoestudo)
# --------------------------------------------------------------------------- #
@app.get("/api/sessoes")
def listar_sessoes(
    uid: str = Query(DEFAULT_UID),
    data_inicio: date | None = Query(None),
    data_fim: date | None = Query(None),
    tipo: str | None = Query(None),
    limite: int | None = Query(None, ge=1, le=1000),
    deslocamento: int = Query(0, ge=0),
    ordem: str = Query("asc", pattern="^(asc|desc)$"),
):
    """Lista sessões do estudante com filtros opcionais, paginação e ordenação."""
    return store.list_sessions(
        _uid(uid),
        data_inicio=data_inicio.isoformat() if data_inicio else None,
        data_fim=data_fim.isoformat() if data_fim else None,
        tipo=tipo,
        limite=limite,
        deslocamento=deslocamento,
        ordem=ordem,
    )


@app.get("/api/sessoes/total")
def total_sessoes(uid: str = Query(DEFAULT_UID)):
    return {"total": store.count_sessions(_uid(uid))}


@app.post("/api/sessoes", status_code=201)
def criar_sessao(sessao: SessionIn, uid: str = Query(DEFAULT_UID)):
    payload = sessao.model_dump(mode="json")
    payload["id"] = uuid.uuid4().hex[:12]
    payload["hora"] = datetime.now().isoformat(timespec="seconds")
    criada = store.add_session(_uid(uid), payload)
    _invalidar_cache(_uid(uid))
    return criada


@app.patch("/api/sessoes/{session_id}")
def atualizar_sessao(
    session_id: str, alteracoes: dict[str, Any], uid: str = Query(DEFAULT_UID)
):
    """Atualiza parcialmente uma sessão existente (valida o resultado)."""
    uid = _uid(uid)
    atual = next(
        (s for s in store.list_sessions(uid) if s["id"] == session_id), None
    )
    if atual is None:
        raise HTTPException(status_code=404, detail="Sessão não encontrada.")
    permitidos = {"data", "tipo", "duracao_min", "conteudo", "banda_hsk", "notas"}
    desconhecidos = set(alteracoes or {}) - permitidos
    if desconhecidos:
        raise HTTPException(
            status_code=422,
            detail=f"Campos desconhecidos: {', '.join(sorted(desconhecidos))}.",
        )
    try:
        validado = SessionIn(**{**atual, **(alteracoes or {})}).model_dump(mode="json")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    atualizada = store.update_session(uid, session_id, validado)
    if atualizada is None:
        raise HTTPException(status_code=404, detail="Sessão não encontrada.")
    _invalidar_cache(uid)
    return atualizada


@app.delete("/api/sessoes/{session_id}")
def remover_sessao(session_id: str, uid: str = Query(DEFAULT_UID)):
    if not store.delete_session(_uid(uid), session_id):
        raise HTTPException(status_code=404, detail="Sessão não encontrada.")
    _invalidar_cache(_uid(uid))
    return {"removido": session_id}


# --------------------------------------------------------------------------- #
# rotas: atividades / exercícios / testes
# --------------------------------------------------------------------------- #
def _com_percentual(registro: dict[str, Any]) -> dict[str, Any]:
    itens = max(1, int(registro.get("itens", 0) or 0))
    registro["percentual"] = round(int(registro.get("acertos", 0) or 0) / itens * 100, 1)
    return registro


@app.get("/api/atividades/total")
def total_atividades(uid: str = Query(DEFAULT_UID)):
    return {"total": store.count_activities(_uid(uid))}


@app.get("/api/atividades")
def listar_atividades(
    uid: str = Query(DEFAULT_UID),
    data_inicio: date | None = Query(None),
    data_fim: date | None = Query(None),
    tipo: str | None = Query(None),
    habilidade: str | None = Query(None),
    limite: int | None = Query(None, ge=1, le=1000),
    deslocamento: int = Query(0, ge=0),
    ordem: str = Query("asc", pattern="^(asc|desc)$"),
):
    """Lista atividades do estudante com filtros opcionais, paginação e ordenação."""
    registros = store.list_activities(
        _uid(uid),
        data_inicio=data_inicio.isoformat() if data_inicio else None,
        data_fim=data_fim.isoformat() if data_fim else None,
        tipo=tipo,
        habilidade=habilidade,
        limite=limite,
        deslocamento=deslocamento,
        ordem=ordem,
    )
    return [_com_percentual(dict(a)) for a in registros]


@app.post("/api/atividades", status_code=201)
def criar_atividade(atividade: ActivityIn, uid: str = Query(DEFAULT_UID)):
    if atividade.acertos > atividade.itens:
        raise HTTPException(status_code=422, detail="Acertos não podem exceder o número de itens.")
    payload = atividade.model_dump(mode="json")
    payload["id"] = uuid.uuid4().hex[:12]
    payload["hora"] = datetime.now().isoformat(timespec="seconds")
    payload = _com_percentual(payload)
    criada = _com_percentual(store.add_activity(_uid(uid), payload))
    _invalidar_cache(_uid(uid))
    return criada


@app.patch("/api/atividades/{activity_id}")
def atualizar_atividade(
    activity_id: str, alteracoes: dict[str, Any], uid: str = Query(DEFAULT_UID)
):
    """Atualiza parcialmente uma atividade existente (valida o resultado)."""
    uid = _uid(uid)
    atual = next(
        (a for a in store.list_activities(uid) if a["id"] == activity_id), None
    )
    if atual is None:
        raise HTTPException(status_code=404, detail="Atividade não encontrada.")
    permitidos = {
        "data", "tipo", "habilidade", "titulo", "banda_hsk", "itens", "acertos", "duracao_min", "notas"
    }
    desconhecidos = set(alteracoes or {}) - permitidos
    if desconhecidos:
        raise HTTPException(
            status_code=422,
            detail=f"Campos desconhecidos: {', '.join(sorted(desconhecidos))}.",
        )
    try:
        validado = ActivityIn(**{**atual, **(alteracoes or {})}).model_dump(mode="json")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if validado["acertos"] > validado["itens"]:
        raise HTTPException(status_code=422, detail="Acertos não podem exceder o número de itens.")
    atualizada = store.update_activity(uid, activity_id, validado)
    if atualizada is None:
        raise HTTPException(status_code=404, detail="Atividade não encontrada.")
    _invalidar_cache(uid)
    return _com_percentual(atualizada)


@app.delete("/api/atividades/{activity_id}")
def remover_atividade(activity_id: str, uid: str = Query(DEFAULT_UID)):
    if not store.delete_activity(_uid(uid), activity_id):
        raise HTTPException(status_code=404, detail="Atividade não encontrada.")
    _invalidar_cache(_uid(uid))
    return {"removido": activity_id}


# --------------------------------------------------------------------------- #
# rotas: painel de análise / projeções
# --------------------------------------------------------------------------- #
@app.get("/api/dashboard")
def dashboard(
    uid: str = Query(DEFAULT_UID),
    data: date | None = Query(None),
    periodo: str | None = Query(None, description="30 | 90 | 365 | tudo (padrão)"),
):
    """Painel de performance: contagens, desempenho, projeções e análise."""
    painel = _painel(_uid(uid), data, periodo)
    painel["_acumulado_dias"] = painel.pop("_acumulado_dias", None)
    return painel


@app.get("/api/projecao")
def projecao(uid: str = Query(DEFAULT_UID), data: date | None = Query(None)):
    """Curvas de projeção de estudo (previsto x projetado x potencial máximo)."""
    painel = _painel(_uid(uid), data)
    return {
        "projecao": painel["projecao"],
        "bandas": painel["bandas"],
        "previsao_bandas": painel["previsao_bandas"],
        "diagnostico": painel["diagnostico"],
        "potencial": painel["potencial"],
    }


@app.get("/api/analise")
def analise(uid: str = Query(DEFAULT_UID), data: date | None = Query(None)):
    """Painel de análise: desempenho, consistência, diagnóstico e plano."""
    painel = _painel(_uid(uid), data)
    return {
        "desempenho": painel["desempenho"],
        "consistencia": painel["consistencia"],
        "diagnostico": painel["diagnostico"],
        "plano_estudo": painel["plano_estudo"],
        "por_mes": painel["por_mes"],
        "por_banda": painel["por_banda"],
    }


@app.get("/api/resumo")
def resumo(uid: str = Query(DEFAULT_UID), data: date | None = Query(None)):
    """Totais de performance: aulas, atividades, exercícios, horas, testes, simulados."""
    painel = _painel(_uid(uid), data)
    return painel["resumo"]


# --------------------------------------------------------------------------- #
# rotas: exportação e backup
# --------------------------------------------------------------------------- #
@app.get("/api/export")
def exportar(
    uid: str = Query(DEFAULT_UID),
    formato: str = Query("csv", pattern="^(csv|json)$"),
    data_inicio: date | None = Query(None),
    data_fim: date | None = Query(None),
):
    """Exporta sessões e atividades do estudante em CSV ou JSON."""
    uid = _uid(uid)
    filtros = {
        "data_inicio": data_inicio.isoformat() if data_inicio else None,
        "data_fim": data_fim.isoformat() if data_fim else None,
    }
    sessoes = store.list_sessions(uid, **filtros)
    atividades = [_com_percentual(dict(a)) for a in store.list_activities(uid, **filtros)]

    if formato == "json":
        corpo = json.dumps(
            {"uid": uid, "perfil": _perfil_ou_padrao(uid), "sessoes": sessoes, "atividades": atividades},
            ensure_ascii=False,
            indent=2,
        )
        return Response(
            content=corpo,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="dashboard-{uid}.json"'},
        )

    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["tipo_registro", "id", "data", "hora", "tipo", "hab/conteudo", "itens", "acertos", "percentual", "duracao_min", "banda_hsk", "notas"])
    for s in sessoes:
        escritor.writerow([
            "sessao", s["id"], s["data"], s["hora"], s["tipo"], s.get("conteudo", ""), "", "", "",
            s["duracao_min"], s["banda_hsk"], s.get("notas", ""),
        ])
    for a in atividades:
        escritor.writerow([
            "atividade", a["id"], a["data"], a["hora"], a["tipo"], a.get("titulo", ""),
            a["itens"], a["acertos"], a["percentual"], a["duracao_min"], a["banda_hsk"], a.get("notas", ""),
        ])
    return Response(
        content=saida.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="dashboard-{uid}.csv"'},
    )


@app.get("/api/backup")
def backup(uid: str = Query(DEFAULT_UID)):
    """Baixa um snapshot do banco contendo apenas os dados do estudante."""
    uid = _uid(uid)
    conteudo = {
        "exportado_em": datetime.now().isoformat(timespec="seconds"),
        "schema_version": store.schema_version,
        "uid": uid,
        "perfil": _perfil_ou_padrao(uid),
        "sessions": store.list_sessions(uid),
        "activities": store.list_activities(uid),
    }
    return JSONResponse(
        conteudo,
        headers={"Content-Disposition": f'attachment; filename="backup-{uid}.json"'},
    )


@app.post("/api/backup/restaurar")
def restaurar_backup(payload: dict[str, Any], uid: str = Query(DEFAULT_UID)):
    """Restaura um snapshot gerado por /api/backup para o estudante."""
    uid = _uid(uid)
    perfil = payload.get("perfil") or {}
    sessoes = payload.get("sessions") or []
    atividades = payload.get("activities") or []
    if not isinstance(sessoes, list) or not isinstance(atividades, list):
        raise HTTPException(status_code=422, detail="Snapshot inválido.")
    try:
        perfil = LearnerProfile(**perfil).model_dump(mode="json")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Perfil inválido: {exc}") from exc
    store.substituir_dados(uid, perfil, sessoes, atividades)
    _invalidar_cache(uid)
    return {"ok": True, "sessoes": len(sessoes), "atividades": len(atividades)}


# --------------------------------------------------------------------------- #
# rotas: dados de demonstração
# --------------------------------------------------------------------------- #
@app.post("/api/demo")
def popular_demo(uid: str = Query(DEFAULT_UID)):
    """Gera 12 semanas de registros de exemplo que se encaixam na escala HSK de referência."""
    uid = _uid(uid)
    hoje = date.today()
    inicio = hoje - timedelta(days=83)

    perfil = LearnerProfile(
        nome="Estudante Demo",
        iniciou_em=inicio,
        meta_hsk=4,
        nivel_inicial=0,
        minutos_semana=240,
        palavras_conhecidas=820,
        potenciais={"vocabulario": 90, "audicao": 85, "leitura": 80, "escrita": 75, "fala": 78},
    ).model_dump(mode="json")
    store.save_profile(uid, perfil)

    nv_conteudos = ["Aula 1 — Introdução", "Aula 2 — Conteúdos base", "Aula 3 — Revisão", "Aula 4 — Prática", "Aula 5 — Preparação para teste"]
    tipos_estudo = ["vocabulario", "audicao", "leitura", "escrita", "fala"]
    titulos = {
        "vocabulario": "Exercício de vocabulário",
        "audicao": "Exercício de audição",
        "leitura": "Exercício de leitura",
        "escrita": "Exercício de escrita",
        "fala": "Exercício de fala",
    }

    sessions = []
    activities = []
    for dia in range(0, 84):
        d = inicio + timedelta(days=dia)
        # 3 aulas por semana (seg, qua, sex) + autoestudo
        if d.weekday() in (0, 2, 4):
            sessions.append(
                {
                    "id": uuid.uuid4().hex[:12],
                    "hora": datetime.combine(d, datetime.now().time()).isoformat(timespec="seconds"),
                    "data": d.isoformat(),
                    "tipo": "aula",
                    "duracao_min": 60 if dia < 60 else 45,
                    "conteudo": nv_conteudos[dia % len(nv_conteudos)],
                    "banda_hsk": min(4, 1 + dia // 28),
                    "notas": "",
                }
            )
        elif d.weekday() in (1, 3, 5) and dia % 3 != 0:
            sessions.append(
                {
                    "id": uuid.uuid4().hex[:12],
                    "hora": datetime.combine(d, datetime.now().time()).isoformat(timespec="seconds"),
                    "data": d.isoformat(),
                    "tipo": "autoestudo",
                    "duracao_min": 25,
                    "conteudo": "Revisão (autoestudo)",
                    "banda_hsk": min(4, 1 + dia // 28),
                    "notas": "",
                }
            )
        if dia % 2 == 0:
            hab = tipos_estudo[(dia // 2) % len(tipos_estudo)]
            itens = 20 if hab == "vocabulario" else 10
            base = 0.55 + 0.35 * (dia / 84)
            acertos = max(1, min(itens, int(round(itens * (base + ((dia % 5) - 2) * 0.03)))))
            activities_demo = {
                "id": uuid.uuid4().hex[:12],
                "hora": datetime.combine(d, datetime.now().time()).isoformat(timespec="seconds"),
                "data": d.isoformat(),
                "tipo": "exercicio",
                "habilidade": hab,
                "titulo": titulos[hab],
                "banda_hsk": min(4, 1 + dia // 28),
                "itens": itens,
                "acertos": acertos,
                "duracao_min": 20 if hab in ("audicao", "leitura") else 15,
                "notas": "",
            }
            activities.append(activities_demo)
        if dia in (27, 55, 78):
            sessions.append(
                {
                    "id": uuid.uuid4().hex[:12],
                    "hora": datetime.combine(d, datetime.now().time()).isoformat(timespec="seconds"),
                    "data": d.isoformat(),
                    "tipo": "simulada",
                    "duracao_min": 90,
                    "conteudo": f"Simulado — banda {min(4, 1 + dia // 28)}",
                    "banda_hsk": min(4, 1 + dia // 28),
                    "notas": "Prova simulada completa",
                }
            )
            activities.append(
                {
                    "id": uuid.uuid4().hex[:12],
                    "hora": datetime.combine(d, datetime.now().time()).isoformat(timespec="seconds"),
                    "data": d.isoformat(),
                    "tipo": "simulada",
                    "habilidade": "audicao",
                    "titulo": f"Simulado — banda {min(4, 1 + dia // 28)}",
                    "banda_hsk": min(4, 1 + dia // 28),
                    "itens": 100,
                    "acertos": int(60 + dia * 0.12),
                    "duracao_min": 90,
                    "notas": "",
                }
            )
    store.substituir_dados(uid, perfil, sessions, activities)
    _invalidar_cache(uid)

    return {"ok": True, "sessoes": len(sessions), "atividades": len(activities), "uid": uid}
    


@app.post("/api/reset")
def resetar(uid: str = Query(DEFAULT_UID)):
    """Apaga todos os registros do estudante."""
    store.reset(_uid(uid))
    _invalidar_cache(_uid(uid))
    return {"ok": True}
