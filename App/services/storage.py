"""
storage.py

Persistência do dashboard de performance de estudo em SQLite.

Banco: `App/data/dashboard.db` (configurável por `DB_PATH`).

Arquitetura:
    estudantes   — perfil 1:1 por uid (PK uid, CHECKs de faixa/integridade)
    sessoes      — aulas/sessões (FK uid → estudantes, ON DELETE CASCADE)
    atividades   — exercícios/atividades/testes (FK uid, CHECK acertos <= itens)
    schema_versoes — histórico de migrações aplicadas

Recursos:
    - WAL + foreign_keys + busy_timeout: leituras não bloqueiam escritas e
      múltiplos processos podem acessar o mesmo arquivo.
    - Transações explícitas (BEGIN IMMEDIATE) para operações compostas
      (ex.: inserir estudante + registros da demo).
    - Índices em (uid, data) e (uid, tipo/habilidade).
    - Migrações versionadas via `PRAGMA user_version` (ver migrations.py).
    - Script `App/services/migrate_json.py` importa dados do antigo store.json.
    - API pública compatível com o antigo Store JSON (mesmos métodos).
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Generator

from App.services import migrations

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DEFAULT_DB = DATA_DIR / "dashboard.db"

# Caminho do banco; pode ser sobrescrito por variável de ambiente.
DB_PATH = Path(os.environ.get("DB_PATH", str(DEFAULT_DB)))

_PERFIL_DEFAULTS: dict[str, Any] = {
    "nome": "Estudante",
    "iniciou_em": date.today().isoformat(),
    "meta_hsk": 4,
    "nivel_inicial": 0,
    "minutos_semana": 180,
    "horas_por_aula": 1.0,
    "palavras_conhecidas": 0,
    "data_avaliacao": None,
    "potenciais": {},
}

_SESSAO_DEFAULTS: dict[str, Any] = {
    "hora": None,
    "tipo": "aula",
    "conteudo": "",
    "banda_hsk": 1,
    "notas": "",
}

_ATIVIDADE_DEFAULTS: dict[str, Any] = {
    "hora": None,
    "tipo": "exercicio",
    "habilidade": "vocabulario",
    "titulo": "",
    "banda_hsk": 1,
    "itens": 10,
    "acertos": 0,
    "duracao_min": 15,
    "notas": "",
}


def _dt(valor: Any) -> str:
    if isinstance(valor, (date, datetime)):
        return valor.isoformat()[:10]
    return str(valor)[:10]


def _tot_str(valor: Any) -> str:
    if isinstance(valor, datetime):
        return valor.isoformat(timespec="seconds")
    if isinstance(valor, date):
        return datetime.combine(valor, datetime.min.time()).isoformat(timespec="seconds")
    return str(valor)


class Store:
    """Repositório SQLite para perfis, sessões e atividades."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else Path(DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = self._abrir()
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ #
    # conexão / transações
    # ------------------------------------------------------------------ #
    def _abrir(self) -> sqlite3.Connection:
        # check_same_thread=False: o FastAPI pode atender a mesma Store em
        # threads diferentes; o acesso é serializado por self._lock.
        conn = migrations.conectar(str(self.path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def _tx(self, write: bool = True) -> Generator[sqlite3.Connection, None, None]:
        """Transação: BEGIN IMMEDIATE para escrita (evita deadlock WAL)."""
        with self._lock:
            if not self._conn.in_transaction:
                self._conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield self._conn
                if self._conn.in_transaction:
                    self._conn.execute("COMMIT")
            except Exception:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @property
    def schema_version(self) -> int:
        return migrations.versao_schema(self._conn)

    # ------------------------------------------------------------------ #
    # estudantes / perfil
    # ------------------------------------------------------------------ #
    def _garantir_estudante(self, conn: sqlite3.Connection, uid: str) -> None:
        conn.execute(
            "INSERT OR IGNORE INTO estudantes (uid, iniciou_em) VALUES (?, ?)",
            (uid, date.today().isoformat()),
        )

    def _perfil_para_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        perfil = {
            "nome": row["nome"],
            "iniciou_em": row["iniciou_em"],
            "meta_hsk": row["meta_hsk"],
            "nivel_inicial": row["nivel_inicial"],
            "minutos_semana": row["minutos_semana"],
            "horas_por_aula": row["horas_por_aula"],
            "palavras_conhecidas": row["palavras_conhecidas"],
            "data_avaliacao": row["data_avaliacao"],
            "potenciais": json.loads(row["potenciais"] or "{}"),
        }
        return perfil

    def has_profile(self, uid: str) -> bool:
        """Indica se o estudante tem perfil salvo (usado na versão do cache)."""
        with self._tx(write=False):
            row = self._conn.execute(
                "SELECT 1 FROM estudantes WHERE uid = ?", (uid,)
            ).fetchone()
        return row is not None

    def get_profile(self, uid: str) -> dict[str, Any] | None:
        with self._tx(write=False):
            row = self._conn.execute(
                "SELECT * FROM estudantes WHERE uid = ?", (uid,)
            ).fetchone()
        if row is None:
            return None
        perfil = self._perfil_para_dict(row)
        return perfil

    def _valor_perfil(self, uid: str, payload: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
        dados = {**_PERFIL_DEFAULTS, **(payload or {})}
        potenciais = dados["potenciais"]
        if isinstance(potenciais, (str, bytes)):
            potenciais = json.loads(potenciais or "{}")
        valores = {
            "uid": uid,
            "nome": dados["nome"],
            "iniciou_em": _dt(dados["iniciou_em"]),
            "meta_hsk": int(dados["meta_hsk"]),
            "nivel_inicial": int(dados["nivel_inicial"]),
            "minutos_semana": int(dados["minutos_semana"]),
            "horas_por_aula": float(dados["horas_por_aula"]),
            "palavras_conhecidas": int(dados["palavras_conhecidas"] or 0),
            "data_avaliacao": _dt(dados["data_avaliacao"]) if dados.get("data_avaliacao") else None,
            "potenciais": json.dumps(potenciais or {}, ensure_ascii=False),
        }
        saida = {
            "nome": valores["nome"],
            "iniciou_em": valores["iniciou_em"],
            "meta_hsk": valores["meta_hsk"],
            "nivel_inicial": valores["nivel_inicial"],
            "minutos_semana": valores["minutos_semana"],
            "horas_por_aula": valores["horas_por_aula"],
            "palavras_conhecidas": valores["palavras_conhecidas"],
            "data_avaliacao": valores["data_avaliacao"],
            "potenciais": potenciais,
        }
        return valores, saida  # type: ignore[return-value]

    def _upsert_perfil(self, conn: sqlite3.Connection, uid: str, payload: dict[str, Any]) -> dict[str, Any]:
        valores, saida = self._valor_perfil(uid, payload)
        conn.execute(
            """
            INSERT INTO estudantes (
                uid, nome, iniciou_em, meta_hsk, nivel_inicial, minutos_semana,
                horas_por_aula, palavras_conhecidas, data_avaliacao, potenciais
            ) VALUES (
                :uid, :nome, :iniciou_em, :meta_hsk, :nivel_inicial, :minutos_semana,
                :horas_por_aula, :palavras_conhecidas, :data_avaliacao, :potenciais
            )
            ON CONFLICT(uid) DO UPDATE SET
                nome = excluded.nome,
                iniciou_em = excluded.iniciou_em,
                meta_hsk = excluded.meta_hsk,
                nivel_inicial = excluded.nivel_inicial,
                minutos_semana = excluded.minutos_semana,
                horas_por_aula = excluded.horas_por_aula,
                palavras_conhecidas = excluded.palavras_conhecidas,
                data_avaliacao = excluded.data_avaliacao,
                potenciais = excluded.potenciais,
                atualizado_em = strftime('%Y-%m-%dT%H:%M:%S', 'now')
            """,
            valores,
        )
        return saida

    def save_profile(self, uid: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._tx():
            return self._upsert_perfil(self._conn, uid, payload)

    # ------------------------------------------------------------------ #
    # sessões
    # ------------------------------------------------------------------ #
    def _sessao_para_dict(self, row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "uid": row["uid"],
            "data": row["data"],
            "hora": row.get("hora") if isinstance(row, dict) else row["hora"],
            "tipo": row["tipo"],
            "duracao_min": row["duracao_min"],
            "conteudo": row["conteudo"],
            "banda_hsk": row["banda_hsk"],
            "notas": row["notas"],
        }

    def list_sessions(
        self,
        uid: str,
        data_inicio: str | None = None,
        data_fim: str | None = None,
        tipo: str | None = None,
        limite: int | None = None,
        deslocamento: int = 0,
        ordem: str = "asc",
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM sessoes WHERE uid = ?"
        params: list[Any] = [uid]
        if data_inicio:
            sql += " AND data >= ?"
            params.append(data_inicio)
        if data_fim:
            sql += " AND data <= ?"
            params.append(data_fim)
        if tipo:
            sql += " AND tipo = ?"
            params.append(tipo)
        sql += " ORDER BY data DESC, id DESC" if ordem == "desc" else " ORDER BY data, id"
        if limite is not None:
            sql += " LIMIT ? OFFSET ?"
            params.extend([int(limite), int(deslocamento)])
        with self._tx(write=False):
            rows = self._conn.execute(sql, params).fetchall()
        return [self._sessao_para_dict(r) for r in rows]

    def _insert_session(self, conn: sqlite3.Connection, uid: str, payload: dict[str, Any]) -> dict[str, Any]:
        dados = {**_SESSAO_DEFAULTS, **(payload or {})}
        sessao = {
            "id": dados.get("id") or _novo_id(),
            "uid": uid,
            "data": _dt(dados.get("data") or date.today()),
            "hora": _tot_str(dados.get("hora") or datetime.now()),
            "tipo": dados["tipo"],
            "duracao_min": int(dados["duracao_min"]),
            "conteudo": str(dados.get("conteudo") or ""),
            "banda_hsk": int(dados.get("banda_hsk") or 1),
            "notas": str(dados.get("notas") or ""),
        }
        self._garantir_estudante(conn, uid)
        conn.execute(
            """
            INSERT INTO sessoes (id, uid, data, hora, tipo, duracao_min, conteudo, banda_hsk, notas)
            VALUES (:id, :uid, :data, :hora, :tipo, :duracao_min, :conteudo, :banda_hsk, :notas)
            """,
            sessao,
        )
        return self._sessao_para_dict(sessao)  # type: ignore[arg-type]

    def add_session(self, uid: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._tx():
            return self._insert_session(self._conn, uid, payload)

    def update_session(self, uid: str, session_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        """Atualiza uma sessão existente (somente os campos enviados)."""
        atual = self._get_session(uid, session_id)
        if atual is None:
            return None
        dados = {**atual, **(payload or {})}
        valores = {
            "id": session_id,
            "uid": uid,
            "data": _dt(dados.get("data") or atual["data"]),
            "hora": atual.get("hora"),
            "tipo": dados["tipo"],
            "duracao_min": int(dados["duracao_min"]),
            "conteudo": str(dados.get("conteudo") or ""),
            "banda_hsk": int(dados.get("banda_hsk") or 1),
            "notas": str(dados.get("notas") or ""),
        }
        with self._tx():
            self._conn.execute(
                """
                UPDATE sessoes
                   SET data = :data, tipo = :tipo, duracao_min = :duracao_min,
                       conteudo = :conteudo, banda_hsk = :banda_hsk, notas = :notas
                 WHERE uid = :uid AND id = :id
                """,
                valores,
            )
        return self._sessao_para_dict(valores)  # type: ignore[arg-type]

    def _get_session(self, uid: str, session_id: str) -> dict[str, Any] | None:
        with self._tx(write=False):
            row = self._conn.execute(
                "SELECT * FROM sessoes WHERE uid = ? AND id = ?", (uid, session_id)
            ).fetchone()
        return self._sessao_para_dict(row) if row is not None else None

    def delete_session(self, uid: str, session_id: str) -> bool:
        with self._tx():
            cur = self._conn.execute(
                "DELETE FROM sessoes WHERE uid = ? AND id = ?", (uid, session_id)
            )
        return cur.rowcount > 0

    def count_sessions(self, uid: str) -> int:
        with self._tx(write=False):
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM sessoes WHERE uid = ?", (uid,)
            ).fetchone()
        return int(row["n"])

    # ------------------------------------------------------------------ #
    # atividades
    # ------------------------------------------------------------------ #
    def _atividade_para_dict(self, row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "uid": row["uid"],
            "data": row["data"],
            "hora": row.get("hora") if isinstance(row, dict) else row["hora"],
            "tipo": row["tipo"],
            "habilidade": row["habilidade"],
            "titulo": row["titulo"],
            "banda_hsk": row["banda_hsk"],
            "itens": row["itens"],
            "acertos": row["acertos"],
            "duracao_min": row["duracao_min"],
            "notas": row["notas"],
        }

    def list_activities(
        self,
        uid: str,
        data_inicio: str | None = None,
        data_fim: str | None = None,
        tipo: str | None = None,
        habilidade: str | None = None,
        limite: int | None = None,
        deslocamento: int = 0,
        ordem: str = "asc",
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM atividades WHERE uid = ?"
        params: list[Any] = [uid]
        if data_inicio:
            sql += " AND data >= ?"
            params.append(data_inicio)
        if data_fim:
            sql += " AND data <= ?"
            params.append(data_fim)
        if tipo:
            sql += " AND tipo = ?"
            params.append(tipo)
        if habilidade:
            sql += " AND habilidade = ?"
            params.append(habilidade)
        sql += " ORDER BY data DESC, id DESC" if ordem == "desc" else " ORDER BY data, id"
        if limite is not None:
            sql += " LIMIT ? OFFSET ?"
            params.extend([int(limite), int(deslocamento)])
        with self._tx(write=False):
            rows = self._conn.execute(sql, params).fetchall()
        return [self._atividade_para_dict(r) for r in rows]

    def _insert_activity(self, conn: sqlite3.Connection, uid: str, payload: dict[str, Any]) -> dict[str, Any]:
        dados = {**_ATIVIDADE_DEFAULTS, **(payload or {})}
        atividade = {
            "id": dados.get("id") or _novo_id(),
            "uid": uid,
            "data": _dt(dados.get("data") or date.today()),
            "hora": _tot_str(dados.get("hora") or datetime.now()),
            "tipo": dados["tipo"],
            "habilidade": dados["habilidade"],
            "titulo": str(dados.get("titulo") or ""),
            "banda_hsk": int(dados.get("banda_hsk") or 1),
            "itens": int(dados["itens"]),
            "acertos": int(dados.get("acertos") or 0),
            "duracao_min": int(dados.get("duracao_min") or 0),
            "notas": str(dados.get("notas") or ""),
        }
        self._garantir_estudante(conn, uid)
        conn.execute(
            """
            INSERT INTO atividades (
                id, uid, data, hora, tipo, habilidade, titulo, banda_hsk,
                itens, acertos, duracao_min, notas
            ) VALUES (
                :id, :uid, :data, :hora, :tipo, :habilidade, :titulo, :banda_hsk,
                :itens, :acertos, :duracao_min, :notas
            )
            """,
            atividade,
        )
        return self._atividade_para_dict(atividade)  # type: ignore[arg-type]

    def add_activity(self, uid: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._tx():
            return self._insert_activity(self._conn, uid, payload)

    def update_activity(self, uid: str, activity_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        """Atualiza uma atividade existente (somente os campos enviados)."""
        atual = self._get_activity(uid, activity_id)
        if atual is None:
            return None
        dados = {**atual, **(payload or {})}
        itens = int(dados["itens"])
        acertos = int(dados.get("acertos") or 0)
        if acertos > itens:
            raise ValueError("Acertos não podem exceder o número de itens.")
        valores = {
            "id": activity_id,
            "uid": uid,
            "data": _dt(dados.get("data") or atual["data"]),
            "hora": atual.get("hora"),
            "tipo": dados["tipo"],
            "habilidade": dados["habilidade"],
            "titulo": str(dados.get("titulo") or ""),
            "banda_hsk": int(dados.get("banda_hsk") or 1),
            "itens": itens,
            "acertos": acertos,
            "duracao_min": int(dados.get("duracao_min") or 0),
            "notas": str(dados.get("notas") or ""),
        }
        with self._tx():
            self._conn.execute(
                """
                UPDATE atividades
                   SET data = :data, tipo = :tipo, habilidade = :habilidade,
                       titulo = :titulo, banda_hsk = :banda_hsk, itens = :itens,
                       acertos = :acertos, duracao_min = :duracao_min, notas = :notas
                 WHERE uid = :uid AND id = :id
                """,
                valores,
            )
        return self._atividade_para_dict(valores)  # type: ignore[arg-type]

    def _get_activity(self, uid: str, activity_id: str) -> dict[str, Any] | None:
        with self._tx(write=False):
            row = self._conn.execute(
                "SELECT * FROM atividades WHERE uid = ? AND id = ?", (uid, activity_id)
            ).fetchone()
        return self._atividade_para_dict(row) if row is not None else None

    def delete_activity(self, uid: str, activity_id: str) -> bool:
        with self._tx():
            cur = self._conn.execute(
                "DELETE FROM atividades WHERE uid = ? AND id = ?", (uid, activity_id)
            )
        return cur.rowcount > 0

    def count_activities(self, uid: str) -> int:
        with self._tx(write=False):
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM atividades WHERE uid = ?", (uid,)
            ).fetchone()
        return int(row["n"])

    # ------------------------------------------------------------------ #
    # operações compostas / utilitárias
    # ------------------------------------------------------------------ #
    def reset(self, uid: str) -> None:
        """Apaga perfil, sessões e atividades do estudante (cascade)."""
        with self._tx():
            self._conn.execute("DELETE FROM estudantes WHERE uid = ?", (uid,))

    def limpar_tudo(self) -> None:
        with self._tx():
            self._conn.execute("DELETE FROM estudantes")

    def substituir_dados(
        self,
        uid: str,
        perfil: dict[str, Any],
        sessoes: list[dict[str, Any]],
        atividades: list[dict[str, Any]],
    ) -> dict[str, int]:
        """Grava perfil + sessões + atividades numa única transação.

        Usado pelo `/api/demo` e pelo importador de store.json.
        """
        # Tudo numa única transação: um erro no meio faz rollback de tudo
        # (perfil, sessões e atividades), sem deixar o estudante pela metade.
        with self._tx():
            self._conn.execute("DELETE FROM sessoes WHERE uid = ?", (uid,))
            self._conn.execute("DELETE FROM atividades WHERE uid = ?", (uid,))
            self._upsert_perfil(self._conn, uid, perfil)
            for sessao in sessoes:
                self._insert_session(self._conn, uid, sessao)
            for atividade in atividades:
                self._insert_activity(self._conn, uid, atividade)
        return {"sessoes": len(sessoes), "atividades": len(atividades)}

    def estatisticas(self) -> dict[str, Any]:
        """Informações do banco (tamanho, contagens, schema, integridade)."""
        with self._tx(write=False):
            estudantes = self._conn.execute(
                "SELECT COUNT(*) AS n FROM estudantes"
            ).fetchone()["n"]
            sessoes = self._conn.execute("SELECT COUNT(*) AS n FROM sessoes").fetchone()["n"]
            atividades = self._conn.execute(
                "SELECT COUNT(*) AS n FROM atividades"
            ).fetchone()["n"]
            fk = self._conn.execute("PRAGMA foreign_key_check").fetchall()
            journal = self._conn.execute("PRAGMA journal_mode").fetchone()[0]
            rapida = self._conn.execute("PRAGMA quick_check").fetchone()[0]
        tam = self.path.stat().st_size if self.path.exists() else 0
        return {
            "banco": str(self.path),
            "tamanho_bytes": tam,
            "estudantes": int(estudantes),
            "sessoes": int(sessoes),
            "atividades": int(atividades),
            "schema_version": self.schema_version,
            "journal_mode": journal,
            "integridade_ok": len(fk) == 0,
            "quick_check": rapida,
        }


def _novo_id() -> str:
    import uuid

    return uuid.uuid4().hex[:12]


def hoje() -> date:
    return date.today()


def agora() -> datetime:
    return datetime.now()