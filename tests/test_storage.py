"""Testes do store SQLite: schema, constraints, transações, migração e concorrência."""

import json
import sqlite3
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from App.services import migrations  # noqa: E402
from App.services.migrate_json import migrar  # noqa: E402
from App.services.storage import Store  # noqa: E402


@pytest.fixture()
def store(tmp_path):
    s = Store(tmp_path / "dashboard.db")
    yield s
    s.close()


def _perfil(**extra):
    base = {
        "nome": "Ana",
        "iniciou_em": "2026-01-01",
        "meta_hsk": 3,
        "nivel_inicial": 0,
        "minutos_semana": 300,
        "horas_por_aula": 1.0,
        "palavras_conhecidas": 0,
        "potenciais": {"vocabulario": 80},
    }
    base.update(extra)
    return base


# --------------------------------------------------------------------------- #
# schema / migrations
# --------------------------------------------------------------------------- #
def test_schema_versionada(store):
    assert store.schema_version == max(n for n, _ in migrations.MIGRATIONS)
    assert store.estatisticas()["journal_mode"].lower() == "wal"
    assert store.estatisticas()["integridade_ok"] is True
    # migrações são idempotentes: reconectar não reaplica
    outro = Store(store.path)
    assert outro.schema_version == store.schema_version
    outro.close()


def test_tabelas_e_indices_existem(store):
    nomes = {
        r[0]
        for r in store._conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','index')"
        ).fetchall()
    }
    assert {"estudantes", "sessoes", "atividades", "schema_versoes"} <= nomes
    assert "idx_sessoes_uid_data" in nomes
    assert "idx_atividades_uid_habilidade" in nomes


# --------------------------------------------------------------------------- #
# constraints
# --------------------------------------------------------------------------- #
def test_check_meta_maior_que_nivel_inicial(store):
    with pytest.raises(sqlite3.IntegrityError):
        store.save_profile("u1", _perfil(meta_hsk=2, nivel_inicial=3))


def test_check_acertos_nao_excede_itens(store):
    with pytest.raises(sqlite3.IntegrityError):
        store.add_activity("u1", {"itens": 5, "acertos": 6})


def test_check_valores_de_tipo(store):
    with pytest.raises(sqlite3.IntegrityError):
        store.add_session("u1", {"tipo": "invalido", "duracao_min": 30})
    with pytest.raises(sqlite3.IntegrityError):
        store.add_activity("u1", {"habilidade": "invalida", "itens": 10})
    with pytest.raises(sqlite3.IntegrityError):
        store.add_session("u1", {"duracao_min": 999})


def test_foreign_key_impede_registro_sem_estudante(store):
    with pytest.raises(sqlite3.IntegrityError):
        store._conn.execute(
            "INSERT INTO sessoes (id, uid, data, duracao_min) VALUES ('x', 'fantasma', '2026-01-01', 60)"
        )


def test_cascade_apaga_sessoes_e_atividades(store):
    store.save_profile("u1", _perfil())
    store.add_session("u1", {"data": "2026-02-01", "duracao_min": 60})
    store.add_activity("u1", {"data": "2026-02-02", "itens": 10, "acertos": 7})
    store.reset("u1")
    assert store.get_profile("u1") is None
    assert store.list_sessions("u1") == []
    assert store.list_activities("u1") == []
    # o estudante foi removido de fato
    assert store._conn.execute("SELECT COUNT(*) FROM estudantes").fetchone()[0] == 0


# --------------------------------------------------------------------------- #
# operações / filtros / paginação
# --------------------------------------------------------------------------- #
def test_perfil_upsert_e_valores_padrao(store):
    assert store.get_profile("novo") is None
    salvo = store.save_profile("u1", {"nome": "Ana"})
    assert salvo["nome"] == "Ana"
    assert salvo["meta_hsk"] == 4
    assert salvo["potenciais"] == {}

    salvo2 = store.save_profile("u1", _perfil(nome="Ana 2"))
    assert salvo2["nome"] == "Ana 2"
    assert store.get_profile("u1")["nome"] == "Ana 2"
    # não duplica linha
    assert store._conn.execute("SELECT COUNT(*) FROM estudantes").fetchone()[0] == 1


def test_filtros_e_paginacao_sessoes(store):
    store.save_profile("u1", _perfil())
    for i in range(10):
        store.add_session(
            "u1", {"data": f"2026-02-{i + 1:02d}", "tipo": "aula" if i % 2 == 0 else "revisao", "duracao_min": 30}
        )
    store.add_session("u2", {"data": "2026-02-05", "duracao_min": 30})

    assert len(store.list_sessions("u1")) == 10
    assert len(store.list_sessions("u2")) == 1
    assert [s["data"] for s in store.list_sessions("u1", data_inicio="2026-02-05")][0] == "2026-02-05"
    assert len(store.list_sessions("u1", data_inicio="2026-02-05", data_fim="2026-02-08")) == 4
    assert len(store.list_sessions("u1", tipo="revisao")) == 5
    assert len(store.list_sessions("u1", limite=3)) == 3
    assert [s["data"] for s in store.list_sessions("u1", limite=2, deslocamento=8)] == [
        "2026-02-09",
        "2026-02-10",
    ]
    assert store.count_sessions("u1") == 10


def test_filtros_atividades(store):
    store.save_profile("u1", _perfil())
    store.add_activity("u1", {"data": "2026-02-01", "habilidade": "vocabulario", "tipo": "exercicio", "itens": 10, "acertos": 8})
    store.add_activity("u1", {"data": "2026-02-02", "habilidade": "audicao", "tipo": "teste", "itens": 10, "acertos": 6})
    store.add_activity("u1", {"data": "2026-02-03", "habilidade": "audicao", "tipo": "exercicio", "itens": 10, "acertos": 7})

    assert len(store.list_activities("u1")) == 3
    assert len(store.list_activities("u1", habilidade="audicao")) == 2
    assert len(store.list_activities("u1", tipo="teste")) == 1
    assert len(store.list_activities("u1", limite=1)) == 1
    assert store.count_activities("u1") == 3


def test_delete_retorna_false_quando_inexistente(store):
    assert store.delete_session("u1", "nao-existe") is False
    assert store.delete_activity("u1", "nao-existe") is False
    store.add_session("u1", {"id": "abc", "duracao_min": 30})
    assert store.delete_session("u1", "abc") is True
    assert store.list_sessions("u1") == []


def test_substituir_dados_troca_tudo_numa_transacao(store):
    store.save_profile("u1", _perfil())
    store.add_session("u1", {"id": "velho", "duracao_min": 60})
    store.substituir_dados(
        "u1",
        _perfil(nome="Novo"),
        [{"id": "novo", "duracao_min": 45}],
        [{"itens": 10, "acertos": 9}],
    )
    assert [s["id"] for s in store.list_sessions("u1")] == ["novo"]
    assert len(store.list_activities("u1")) == 1
    assert store.get_profile("u1")["nome"] == "Novo"


# --------------------------------------------------------------------------- #
# funcionamento em threads (como o FastAPI)
# --------------------------------------------------------------------------- #
def test_acesso_concorrente_de_threads(store):
    store.save_profile("u1", _perfil())
    erros: list[Exception] = []

    def trabalhador(n: int):
        try:
            for i in range(25):
                store.add_session("u1", {"data": f"2026-03-{n + 1:02d}", "duracao_min": 20})
                store.list_sessions("u1")
        except Exception as exc:  # pragma: no cover - só em falha
            erros.append(exc)

    threads = [threading.Thread(target=trabalhador, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert erros == []
    assert store.count_sessions("u1") == 100


# --------------------------------------------------------------------------- #
# migração do store.json
# --------------------------------------------------------------------------- #
def test_migrar_json_legado(tmp_path):
    origem = tmp_path / "store.json"
    origem.write_text(
        json.dumps(
            {
                "estudantes": {
                    "default": {
                        "perfil": _perfil(nome="Demo"),
                        "sessions": [
                            {
                                "id": "s1",
                                "hora": "2026-01-02T10:00:00",
                                "data": "2026-01-02",
                                "tipo": "aula",
                                "duracao_min": 60,
                                "conteudo": "Aula",
                                "banda_hsk": 1,
                                "notas": "",
                            }
                        ],
                        "activities": [
                            {
                                "id": "a1",
                                "hora": "2026-01-02T10:00:00",
                                "data": "2026-01-02",
                                "tipo": "exercicio",
                                "habilidade": "vocabulario",
                                "titulo": "Vocab",
                                "banda_hsk": 1,
                                "itens": 10,
                                "acertos": 8,
                                "duracao_min": 15,
                                "notas": "",
                            }
                        ],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    destino = tmp_path / "dashboard.db"
    resultado = migrar(origem, destino)
    assert resultado == {"estudantes": 1, "sessoes": 1, "atividades": 1}

    s = Store(destino)
    try:
        assert s.get_profile("default")["nome"] == "Demo"
        assert s.list_sessions("default")[0]["id"] == "s1"
        assert s.list_activities("default")[0]["id"] == "a1"
    finally:
        s.close()


def test_estatisticas(store):
    store.save_profile("u1", _perfil())
    store.add_session("u1", {"duracao_min": 30})
    store.add_activity("u1", {"itens": 10, "acertos": 5})
    st = store.estatisticas()
    assert st["estudantes"] == 1
    assert st["sessoes"] == 1
    assert st["atividades"] == 1
    assert st["integridade_ok"] is True
    assert st["tamanho_bytes"] > 0# --------------------------------------------------------------------------- #
# atualização / ordenação / atomicidade
# --------------------------------------------------------------------------- #
def test_update_sessao_e_atividade(store):
    store.save_profile("u1", _perfil())
    s = store.add_session("u1", {"data": "2026-02-01", "duracao_min": 60, "conteudo": "Aula"})
    atualizada = store.update_session("u1", s["id"], {"duracao_min": 45})
    assert atualizada is not None and atualizada["duracao_min"] == 45
    assert atualizada["hora"] == s["hora"]
    assert store.update_session("u1", "naoexiste", {"duracao_min": 45}) is None

    a = store.add_activity("u1", {"itens": 10, "acertos": 5})
    nova = store.update_activity("u1", a["id"], {"itens": 20, "acertos": 18})
    assert nova is not None and nova["acertos"] == 18
    with pytest.raises(ValueError):
        store.update_activity("u1", a["id"], {"acertos": 30})
    assert store.update_activity("u1", "naoexiste", {"itens": 20}) is None


def test_listas_ordenadas_desc(store):
    store.save_profile("u1", _perfil())
    for i in range(3):
        store.add_session("u1", {"data": f"2026-02-0{i + 1}", "duracao_min": 30})
        store.add_activity("u1", {"data": f"2026-02-0{i + 1}", "itens": 10, "acertos": 7})
    assert [s["data"] for s in store.list_sessions("u1", ordem="desc")] == [
        "2026-02-03", "2026-02-02", "2026-02-01"
    ]
    assert [a["data"] for a in store.list_activities("u1", ordem="desc")] == [
        "2026-02-03", "2026-02-02", "2026-02-01"
    ]


def test_substituir_dados_faz_rollback_em_falha(store):
    store.save_profile("u1", _perfil())
    store.add_session("u1", {"id": "antiga", "duracao_min": 60})
    # a segunda sessão é inválida (tipo inexistente): tudo deve voltar atrás
    with pytest.raises(sqlite3.IntegrityError):
        store.substituir_dados(
            "u1",
            _perfil(nome="Novo"),
            [{"id": "nova", "duracao_min": 45}, {"id": "ruim", "tipo": "invalido", "duracao_min": 30}],
            [],
        )
    assert [s["id"] for s in store.list_sessions("u1")] == ["antiga"]
    assert store.get_profile("u1")["nome"] == "Ana"


def test_has_profile(store):
    assert store.has_profile("u1") is False
    store.save_profile("u1", _perfil())
    assert store.has_profile("u1") is True
    store.reset("u1")
    assert store.has_profile("u1") is False