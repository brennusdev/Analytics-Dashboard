"""Testes do motor de projeção (HSK 3.0) e da API."""

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from App.services import projection  # noqa: E402
from App.services.storage import Store  # noqa: E402

HOJE = date(2026, 12, 25)
INICIO = HOJE - timedelta(days=83)


def _perfil(**extra):
    base = {
        "nome": "Teste",
        "iniciou_em": INICIO.isoformat(),
        "meta_hsk": 4,
        "nivel_inicial": 0,
        "minutos_semana": 240,
        "horas_por_aula": 1.0,
        "palavras_conhecidas": 0,
        "potenciais": {"vocabulario": 90, "audicao": 85, "leitura": 80, "escrita": 75, "fala": 70},
    }
    base.update(extra)
    return base


def _sessoes_em_dia():
    """3 aulas de 60min + 3 autoestudos de 20min por semana = 240 min/semana."""
    out = []
    for dia in range(0, 84):
        d = INICIO + timedelta(days=dia)
        if d.weekday() in (0, 2, 4):
            out.append({"data": d.isoformat(), "tipo": "aula", "duracao_min": 60, "banda_hsk": 2})
        elif d.weekday() in (1, 3, 5):
            out.append({"data": d.isoformat(), "tipo": "autoestudo", "duracao_min": 20, "banda_hsk": 2})
    return out


def _atividades():
    out = []
    for dia in range(0, 84, 2):
        d = INICIO + timedelta(days=dia)
        out.append(
            {
                "data": d.isoformat(),
                "tipo": "exercicio",
                "habilidade": ["vocabulario", "audicao", "leitura", "escrita", "fala"][(dia // 2) % 5],
                "itens": 10,
                "acertos": 8,
                "duracao_min": 15,
                "banda_hsk": 2,
            }
        )
    return out


# --------------------------------------------------------------------------- #
# referência HSK
# --------------------------------------------------------------------------- #
def test_banda_por_horas():
    assert projection.banda_por_horas(0)["banda"] == 1
    assert projection.banda_por_horas(60)["banda"] == 2  # 60h conclui a banda 1
    assert projection.banda_por_horas(59)["banda"] == 1
    assert projection.banda_por_horas(2200)["banda"] == 9
    assert projection.banda_por_horas(99999)["banda"] == 9


def test_horas_para_banda():
    assert projection.hours_para_banda(1) == 60
    assert projection.hours_para_banda(9) == 2200
    assert projection.hours_para_banda(0) == 60  # clampa


# --------------------------------------------------------------------------- #
# métricas básicas
# --------------------------------------------------------------------------- #
def test_resumo_contagens():
    sessoes = [
        {"data": "2026-12-01", "tipo": "aula", "duracao_min": 60},
        {"data": "2026-12-02", "tipo": "revisao", "duracao_min": 30},
        {"data": "2026-12-03", "tipo": "simulada", "duracao_min": 90},
    ]
    atividades = [
        {"data": "2026-12-01", "tipo": "exercicio", "itens": 10, "acertos": 8, "duracao_min": 20},
        {"data": "2026-12-02", "tipo": "teste", "itens": 20, "acertos": 14, "duracao_min": 30},
        {"data": "2026-12-03", "tipo": "simulada", "itens": 100, "acertos": 65, "duracao_min": 90},
    ]
    r = projection.resumo_sessões_atuais(sessoes, atividades)
    assert r["aulas"] == 1
    assert r["revisoes"] == 1
    assert r["sessoes_simuladas"] == 1
    assert r["atividades"] == 3
    assert r["exercicios"] == 1
    assert r["testes"] == 1
    assert r["simuladas"] == 1
    assert r["minutos_estudo"] == 320
    assert r["horas_estudo"] == pytest.approx(5.3, abs=0.1)


def test_desempenho_por_habilidade_e_tendencia():
    atividades = [
        {"habilidade": "vocabulario", "itens": 10, "acertos": 5, "percentual": 50, "banda_hsk": 1},
        {"habilidade": "audicao", "itens": 10, "acertos": 9, "percentual": 90, "banda_hsk": 1},
        {"habilidade": "audicao", "itens": 10, "acertos": 9, "percentual": 90, "banda_hsk": 1},
        {"habilidade": "audicao", "itens": 10, "acertos": 10, "percentual": 100, "banda_hsk": 2},
    ]
    d = projection.desempenho_geral(atividades)
    assert d["percentual"] == 82.5
    assert d["por_habilidade"]["vocabulario"]["percentual"] == 50.0
    assert d["por_habilidade"]["audicao"]["percentual"] == pytest.approx(93.3, abs=0.1)
    assert d["tendencia"] > 0


def test_consistencia_sequencia():
    hoje = date(2026, 12, 25)
    sessoes = [{"data": (hoje - timedelta(days=i)).isoformat(), "duracao_min": 30} for i in range(4)]
    c = projection.consistencia(sessoes, [], hoje)
    assert c["sequencia_atual"] == 4
    assert c["dias_ativos_28"] == 4
    assert c["melhor_sequencia"] == 4


# --------------------------------------------------------------------------- #
# projeção
# --------------------------------------------------------------------------- #
def test_projecao_em_dia_nao_atrasa():
    painel = projection.gerar_painel(_perfil(), _sessoes_em_dia(), _atividades(), HOJE)
    proj = painel["projecao"]
    assert proj["realizado_hoje"] >= proj["percentual_meta"] * proj["horas_meta"] / 100 - 1
    assert proj["dias_atraso_projetado"] is None or proj["dias_atraso_projetado"] <= 0
    assert painel["diagnostico"]["status"] in ("em_dia", "adiantado")
    assert len(proj["series"]["previsto"]) > 2
    assert len(proj["series"]["projetado"]) == len(proj["series"]["previsto"])
    assert len(proj["series"]["potencial"]) == len(proj["series"]["previsto"])


def test_projecao_potencial_acima_do_projetado():
    painel = projection.gerar_painel(_perfil(), _sessoes_em_dia(), _atividades(), HOJE)
    series = painel["projecao"]["series"]
    # no fim do horizonte o potencial máximo não pode ser menor que o projetado
    assert series["potencial"][-1]["horas"] >= series["projetado"][-1]["horas"] - 0.1
    assert painel["potencial"]["banda_hsk"] >= painel["bandas"]["atual"]["banda"]


def test_projecao_atrasada_gera_risco():
    # pouca atividade (1 aula de 30min no período todo)
    sessoes = [{"data": (HOJE - timedelta(days=2)).isoformat(), "tipo": "aula", "duracao_min": 30}]
    painel = projection.gerar_painel(_perfil(), sessoes, [], HOJE)
    assert painel["diagnostico"]["status"] in ("atrasado", "risco")
    assert painel["diagnostico"]["riscos"]
    assert painel["projecao"]["dias_atraso_projetado"] is not None
    assert painel["projecao"]["dias_atraso_projetado"] > 0


def test_sem_registros_nao_quebra():
    painel = projection.gerar_painel(_perfil(potenciais={}), [], [], HOJE)
    assert painel["resumo"]["aulas"] == 0
    assert painel["bandas"]["atual"]["banda"] == 1
    assert painel["diagnostico"]["status"] == "risco"
    assert painel["diagnostico"]["recomendacoes"]


def test_nivel_inicial_conta_horas():
    p0 = projection.gerar_painel(_perfil(nivel_inicial=0), [], [], HOJE)
    p3 = projection.gerar_painel(_perfil(nivel_inicial=3, meta_hsk=5), [], [], HOJE)
    assert p3["projecao"]["horas_iniciais"] > p0["projecao"]["horas_iniciais"]
    assert p3["projecao"]["horas_meta"] == 700


def test_palavras_por_horas_interpola():
    assert projection._palavras_por_horas(0) == 0
    assert projection._palavras_por_horas(60) == 500
    assert projection._palavras_por_horas(2200) == 11092
    assert 0 < projection._palavras_por_horas(30) < 500


def test_progresso_vocabulario():
    sessoes = _sessoes_em_dia()
    perfil = _perfil(palavras_conhecidas=5000)
    v = projection.progresso_vocabulario(perfil, sessoes, _atividades(), HOJE)
    assert v["conhecidas"] == 5000
    assert v["horas_estudadas"] > 0
    assert v["status"] in ("acima_do_previsto", "abaixo_do_previsto", "dentro_do_previsto")


def test_plano_estudo_soma_meta():
    painel = projection.gerar_painel(_perfil(), _sessoes_em_dia(), _atividades(), HOJE)
    total = sum(p["minutos_semana"] for p in painel["plano_estudo"])
    assert total == pytest.approx(240, abs=25)


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #
@pytest.fixture()
def client(tmp_path):
    from fastapi.testclient import TestClient

    import App.main as main_module

    original = main_module.store
    main_module.store = Store(tmp_path / "dashboard.db")
    try:
        yield TestClient(main_module.app)
    finally:
        main_module.store = original


def test_api_fluxo_completo(client):
    assert client.get("/api/health").json()["status"] == "ok"

    perfil = client.get("/api/perfil").json()
    assert perfil["meta_hsk"] == 4

    resp = client.put(
        "/api/perfil",
        json={
            "nome": "Ana",
            "iniciou_em": INICIO.isoformat(),
            "meta_hsk": 3,
            "nivel_inicial": 1,
            "minutos_semana": 300,
            "potenciais": {"vocabulario": 80, "audicao": 70},
        },
    )
    assert resp.status_code == 200
    assert resp.json()["nome"] == "Ana"

    s = client.post(
        "/api/sessoes",
        json={"data": HOJE.isoformat(), "tipo": "aula", "duracao_min": 60, "conteudo": "Saudações", "banda_hsk": 1},
    )
    assert s.status_code == 201
    assert "id" in s.json()

    a = client.post(
        "/api/atividades",
        json={
            "data": HOJE.isoformat(),
            "tipo": "exercicio",
            "habilidade": "vocabulario",
            "titulo": "Palavras",
            "itens": 20,
            "acertos": 15,
            "duracao_min": 20,
            "banda_hsk": 1,
        },
    )
    assert a.status_code == 201
    assert a.json()["percentual"] == 75.0

    invalida = client.post("/api/atividades", json={"itens": 5, "acertos": 6})
    assert invalida.status_code == 422

    painel = client.get("/api/dashboard").json()
    assert painel["resumo"]["aulas"] == 1
    assert painel["resumo"]["exercicios"] == 1
    assert painel["resumo"]["horas_estudo"] == pytest.approx(1.3, abs=0.1)
    assert painel["desempenho"]["percentual"] == 75.0
    assert "series" in painel["projecao"]
    assert painel["potencial"]["habilidades"]

    ref = client.get("/api/referencia").json()
    assert "tipos_de_estudo" in ref
    assert ref["horas_hsk9"] == 2200

    proj = client.get("/api/projecao").json()
    assert proj["previsao_bandas"][0]["banda"] == 3

    analise = client.get("/api/analise").json()
    assert analise["diagnostico"]["recomendacoes"]

    voc = client.post("/api/perfil/vocabulario", json={"palavras_conhecidas": 300})
    assert voc.status_code == 200
    assert voc.json()["conhecidas"] == 300

    assert client.delete(f"/api/sessoes/{s.json()['id']}").status_code == 200
    assert client.delete(f"/api/sessoes/{s.json()['id']}").status_code == 404
    assert client.delete(f"/api/atividades/{a.json()['id']}").status_code == 200


def test_api_demo_e_reset(client):
    assert client.post("/api/demo").status_code == 200
    painel = client.get("/api/dashboard").json()
    assert painel["resumo"]["aulas"] > 20
    assert painel["resumo"]["exercicios"] > 20
    assert painel["desempenho"]["percentual"] > 50

    assert client.post("/api/reset").status_code == 200
    painel = client.get("/api/dashboard").json()
    assert painel["resumo"]["aulas"] == 0


def test_api_perfil_invalido(client):
    resp = client.put("/api/perfil", json={"meta_hsk": 2, "nivel_inicial": 3})
    assert resp.status_code == 422
# --------------------------------------------------------------------------- #
# requisições avançadas (filtros, PATCH, export, backup, cache)
# --------------------------------------------------------------------------- #
def test_api_patch_perfil(client):
    original = client.get("/api/perfil").json()
    resp = client.patch("/api/perfil", json={"nome": "Bia", "minutos_semana": 420})
    assert resp.status_code == 200
    dados = resp.json()
    assert dados["nome"] == "Bia"
    assert dados["minutos_semana"] == 420
    # campos não enviados permanecem
    assert dados["meta_hsk"] == original["meta_hsk"]

    # patch inválido (meta <= nível inicial) é recusado
    invalido = client.patch("/api/perfil", json={"meta_hsk": 1, "nivel_inicial": 5})
    assert invalido.status_code == 422
    assert client.get("/api/perfil").json()["nome"] == "Bia"


def test_api_filtros_sessoes_e_total(client):
    for i in range(5):
        client.post(
            "/api/sessoes",
            json={
                "data": f"2026-01-{i + 1:02d}",
                "tipo": "aula" if i % 2 == 0 else "revisao",
                "duracao_min": 30,
                "banda_hsk": 1,
            },
        )
    todas = client.get("/api/sessoes").json()
    assert len(todas) == 5
    assert client.get("/api/sessoes/total").json()["total"] == 5

    filtro_tipo = client.get("/api/sessoes?tipo=revisao").json()
    assert len(filtro_tipo) == 2

    periodo = client.get("/api/sessoes?data_inicio=2026-01-02&data_fim=2026-01-04").json()
    assert [s["data"] for s in periodo] == ["2026-01-02", "2026-01-03", "2026-01-04"]

    pagina = client.get("/api/sessoes?limite=2&deslocamento=3").json()
    assert [s["data"] for s in pagina] == ["2026-01-04", "2026-01-05"]


def test_api_filtros_atividades_e_total(client):
    client.post("/api/atividades", json={"data": "2026-01-01", "habilidade": "vocabulario", "tipo": "exercicio", "itens": 10, "acertos": 8})
    client.post("/api/atividades", json={"data": "2026-01-02", "habilidade": "audicao", "tipo": "teste", "itens": 10, "acertos": 5})
    client.post("/api/atividades", json={"data": "2026-01-03", "habilidade": "audicao", "tipo": "exercicio", "itens": 10, "acertos": 9})

    assert client.get("/api/atividades/total").json()["total"] == 3
    assert len(client.get("/api/atividades?habilidade=audicao").json()) == 2
    assert len(client.get("/api/atividades?tipo=teste").json()) == 1
    assert len(client.get("/api/atividades?limite=1").json()) == 1


def test_api_export_csv_e_json(client):
    client.post("/api/sessoes", json={"data": "2026-02-01", "tipo": "aula", "duracao_min": 60, "conteudo": "Aula 1", "banda_hsk": 1})
    client.post("/api/atividades", json={"data": "2026-02-01", "habilidade": "leitura", "titulo": "Leitura 1", "itens": 10, "acertos": 7, "banda_hsk": 1})

    csv_resp = client.get("/api/export?formato=csv")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "attachment" in csv_resp.headers["content-disposition"]
    linhas = csv_resp.text.splitlines()
    assert linhas[0].startswith("tipo_registro;id;data")
    assert any(l.startswith("sessao;") for l in linhas)
    assert any(l.startswith("atividade;") for l in linhas)

    json_resp = client.get("/api/export?formato=json")
    assert json_resp.status_code == 200
    dados = json_resp.json()
    assert dados["uid"] == "default"
    assert len(dados["sessoes"]) == 1
    assert len(dados["atividades"]) == 1


def test_api_backup_e_restaurar(client):
    client.post("/api/sessoes", json={"data": "2026-02-01", "duracao_min": 45})
    backup = client.get("/api/backup")
    assert backup.status_code == 200
    snapshot = backup.json()
    assert snapshot["schema_version"] >= 1
    assert len(snapshot["sessions"]) == 1

    # apaga tudo e restaura
    client.post("/api/reset")
    assert client.get("/api/dashboard").json()["resumo"]["aulas"] == 0

    rest = client.post("/api/backup/restaurar", json=snapshot)
    assert rest.status_code == 200
    assert rest.json()["sessoes"] == 1
    assert client.get("/api/dashboard").json()["resumo"]["aulas"] == 1


def test_api_restaurar_backup_invalido(client):
    assert client.post("/api/backup/restaurar", json={"sessions": "nao-e-lista"}).status_code == 422
    assert client.post("/api/backup/restaurar", json={"perfil": {"meta_hsk": 1, "nivel_inicial": 6}}).status_code == 422


def test_cache_invalida_apos_escrita(client):
    p1 = client.get("/api/dashboard").json()
    assert p1["resumo"]["aulas"] == 0
    client.post("/api/sessoes", json={"data": date.today().isoformat(), "duracao_min": 60})
    p2 = client.get("/api/dashboard").json()
    assert p2["resumo"]["aulas"] == 1
    assert p2["resumo"]["horas_estudo"] > p1["resumo"]["horas_estudo"]# --------------------------------------------------------------------------- #
# período, PATCH de registros, indicadores por tipo de estudo
# --------------------------------------------------------------------------- #
def test_nova_periodo_filtra_dashboard(client):
    # registros antigos (fora de 90/30 dias) e recentes
    client.post("/api/sessoes", json={"data": (date.today() - timedelta(days=200)).isoformat(), "duracao_min": 60})
    client.post("/api/sessoes", json={"data": (date.today() - timedelta(days=10)).isoformat(), "duracao_min": 60})

    completo = client.get("/api/dashboard").json()
    assert completo["resumo"]["aulas"] == 2
    assert completo["_periodo"] == "tudo"

    janela = client.get("/api/dashboard?periodo=30").json()
    assert janela["resumo"]["aulas"] == 1
    assert janela["_periodo"] == "30"
    assert janela["_janela_inicio"] is not None

    anual = client.get("/api/dashboard?periodo=365").json()
    assert anual["resumo"]["aulas"] == 2

    invalido = client.get("/api/dashboard?periodo=7")
    assert invalido.status_code == 422


def test_resumo_por_tipo_de_estudo():
    painel = projection.gerar_painel(_perfil(), _sessoes_em_dia(), _atividades(), HOJE)
    por_tipo = painel["resumo"]["por_tipo_estudo"]
    assert set(por_tipo) == {"vocabulario", "audicao", "leitura", "escrita", "fala"}
    assert sum(por_tipo.values()) == painel["resumo"]["atividades"]
    assert painel["resumo"]["tipo_mais_estudado"] in por_tipo
    assert painel["resumo"]["tipo_menos_estudado"] in por_tipo


def test_potencial_lacuna_ponderada_e_prioridade():
    painel = projection.gerar_painel(_perfil(), _sessoes_em_dia(), _atividades(), HOJE)
    potencial = painel["potencial"]
    assert 0 <= potencial["lacuna_ponderada"] <= 100
    prioridade = potencial["habilidade_prioritaria"]
    if prioridade is not None:
        assert prioridade["rotulo"]
        assert prioridade["desempenho"] is not None
        desemp = painel["desempenho"]["por_habilidade"][prioridade["habilidade"]]["percentual"]
        assert prioridade["desempenho"] == desemp


def test_diagnostico_aponta_tipo_mais_fraco():
    painel = projection.gerar_painel(_perfil(), _sessoes_em_dia(), _atividades(), HOJE)
    texto = " ".join(painel["diagnostico"]["pontos_fortes"])
    assert "mais fraco" in texto


def test_api_patch_sessao(client):
    s = client.post(
        "/api/sessoes",
        json={"data": "2026-03-10", "tipo": "aula", "duracao_min": 60, "conteudo": "Aula"},
    ).json()
    r = client.patch(f"/api/sessoes/{s['id']}", json={"duracao_min": 45, "conteudo": "Aula revisada"})
    assert r.status_code == 200
    assert r.json()["duracao_min"] == 45
    assert r.json()["conteudo"] == "Aula revisada"
    assert r.json()["hora"] == s["hora"]

    # validação: duração fora da faixa e campo desconhecido
    assert client.patch(f"/api/sessoes/{s['id']}", json={"duracao_min": 999}).status_code == 422
    assert client.patch(f"/api/sessoes/{s['id']}", json={"foo": "bar"}).status_code == 422
    # inexistente
    assert client.patch("/api/sessoes/naoexiste", json={"duracao_min": 60}).status_code == 404

    # o painel reflete a alteração (cache invalidado)
    painel = client.get("/api/dashboard").json()
    assert painel["resumo"]["minutos_aula"] == 45
    assert painel["resumo"]["aulas"] == 1


def test_api_patch_atividade(client):
    a = client.post(
        "/api/atividades",
        json={"data": "2026-03-10", "habilidade": "leitura", "itens": 10, "acertos": 5},
    ).json()
    r = client.patch(f"/api/atividades/{a['id']}", json={"itens": 20, "acertos": 18})
    assert r.status_code == 200
    assert r.json()["percentual"] == 90.0

    assert client.patch(f"/api/atividades/{a['id']}", json={"acertos": 30}).status_code == 422
    assert client.patch(f"/api/atividades/{a['id']}", json={"habilidade": "invalida"}).status_code == 422
    assert client.patch("/api/atividades/naoexiste", json={"itens": 20}).status_code == 404

    painel = client.get("/api/dashboard").json()
    assert painel["desempenho"]["percentual"] == 90.0


def test_api_ordem_descendente(client):
    for i in range(3):
        client.post("/api/sessoes", json={"data": f"2026-04-0{i + 1}", "duracao_min": 30})
    asc = client.get("/api/sessoes").json()
    assert [s["data"] for s in asc] == ["2026-04-01", "2026-04-02", "2026-04-03"]
    desc = client.get("/api/sessoes?ordem=desc").json()
    assert [s["data"] for s in desc] == ["2026-04-03", "2026-04-02", "2026-04-01"]
    semana = client.get("/api/sessoes?limite=2&deslocamento=0&ordem=desc").json()
    assert [s["data"] for s in semana] == ["2026-04-03", "2026-04-02"]