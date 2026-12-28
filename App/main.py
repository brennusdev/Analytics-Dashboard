"""
main.py

Ponto de entrada da aplicação (FastAPI).
Dashboard de PERFORMANCE DE ESTUDO (aulas, atividades, exercícios, desempenho
e projeções). As métricas do ensino de chinês (HSK 3.0) são usadas como escala
de referência — o projeto não é um app para estudar mandarim.

Serve a API REST em /api e o dashboard web em /.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = Store()

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _uid(uid: str | None) -> str:
    return uid or DEFAULT_UID


def _perfil_ou_padrao(uid: str) -> dict[str, Any]:
    perfil = store.get_profile(uid)
    if perfil is None:
        perfil = LearnerProfile().model_dump(mode="json")
    return perfil


def _painel(uid: str, quando: date | None = None) -> dict[str, Any]:
    return projection.gerar_painel(
        _perfil_ou_padrao(uid),
        store.list_sessions(uid),
        store.list_activities(uid),
        quando,
    )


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
    return dados


@app.post("/api/perfil/vocabulario")
def registrar_vocabulario(avaliacao: WordAssessmentIn, uid: str = Query(DEFAULT_UID)):
    uid = _uid(uid)
    perfil = _perfil_ou_padrao(uid)
    perfil["palavras_conhecidas"] = avaliacao.palavras_conhecidas
    perfil["data_avaliacao"] = (avaliacao.data or date.today()).isoformat()
    store.save_profile(uid, perfil)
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
):
    """Lista sessões do estudante com filtros opcionais e paginação."""
    return store.list_sessions(
        _uid(uid),
        data_inicio=data_inicio.isoformat() if data_inicio else None,
        data_fim=data_fim.isoformat() if data_fim else None,
        tipo=tipo,
        limite=limite,
        deslocamento=deslocamento,
    )


@app.get("/api/sessoes/total")
def total_sessoes(uid: str = Query(DEFAULT_UID)):
    return {"total": store.count_sessions(_uid(uid))}


@app.post("/api/sessoes", status_code=201)
def criar_sessao(sessao: SessionIn, uid: str = Query(DEFAULT_UID)):
    payload = sessao.model_dump(mode="json")
    payload["id"] = uuid.uuid4().hex[:12]
    payload["hora"] = datetime.now().isoformat(timespec="seconds")
    return store.add_session(_uid(uid), payload)


@app.delete("/api/sessoes/{session_id}")
def remover_sessao(session_id: str, uid: str = Query(DEFAULT_UID)):
    if not store.delete_session(_uid(uid), session_id):
        raise HTTPException(status_code=404, detail="Sessão não encontrada.")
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
):
    """Lista atividades do estudante com filtros opcionais e paginação."""
    registros = store.list_activities(
        _uid(uid),
        data_inicio=data_inicio.isoformat() if data_inicio else None,
        data_fim=data_fim.isoformat() if data_fim else None,
        tipo=tipo,
        habilidade=habilidade,
        limite=limite,
        deslocamento=deslocamento,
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
    return _com_percentual(store.add_activity(_uid(uid), payload))


@app.delete("/api/atividades/{activity_id}")
def remover_atividade(activity_id: str, uid: str = Query(DEFAULT_UID)):
    if not store.delete_activity(_uid(uid), activity_id):
        raise HTTPException(status_code=404, detail="Atividade não encontrada.")
    return {"removido": activity_id}


# --------------------------------------------------------------------------- #
# rotas: painel de análise / projeções
# --------------------------------------------------------------------------- #
@app.get("/api/dashboard")
def dashboard(uid: str = Query(DEFAULT_UID), data: date | None = Query(None)):
    """Painel de performance: contagens, desempenho, projeções e análise."""
    painel = _painel(_uid(uid), data)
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
# rotas: dados de demonstração
# --------------------------------------------------------------------------- #
@app.post("/api/demo")
def popular_demo(uid: str = Query(DEFAULT_UID)):
    """Gera 12 semanas de registros de exemplo que se encaixam na escala HSK de referência."""
    from datetime import timedelta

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

    return {"ok": True, "sessoes": len(sessions), "atividades": len(activities), "uid": uid}


@app.post("/api/reset")
def resetar(uid: str = Query(DEFAULT_UID)):
    """Apaga todos os registros do estudante."""
    store.reset(_uid(uid))
    return {"ok": True}
