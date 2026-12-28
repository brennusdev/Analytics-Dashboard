"""
migrations.py

Migrations versionadas do banco de dados SQLite do dashboard.

O schema é construído de forma cumulativa: cada entrada da lista MIGRATIONS
é aplicada uma única vez (controlada por PRAGMA user_version) e o arquivo é
guardado em `App/data/dashboard.db`.

Tabelas:
    estudantes   — perfil de cada estudante (1:1)
    sessoes      — aulas / sessões de estudo
    atividades   — exercícios / atividades / testes
"""

from __future__ import annotations

import sqlite3

# --------------------------------------------------------------------------- #
# migrações
# --------------------------------------------------------------------------- #
_MIGRATION_1 = """
CREATE TABLE IF NOT EXISTS estudantes (
    uid                TEXT PRIMARY KEY,
    nome               TEXT NOT NULL DEFAULT 'Estudante',
    iniciou_em         TEXT NOT NULL,
    meta_hsk           INTEGER NOT NULL DEFAULT 4 CHECK (meta_hsk BETWEEN 1 AND 9),
    nivel_inicial      INTEGER NOT NULL DEFAULT 0 CHECK (nivel_inicial BETWEEN 0 AND 9),
    minutos_semana     INTEGER NOT NULL DEFAULT 180 CHECK (minutos_semana BETWEEN 30 AND 1800),
    horas_por_aula     REAL NOT NULL DEFAULT 1.0 CHECK (horas_por_aula > 0),
    palavras_conhecidas INTEGER NOT NULL DEFAULT 0 CHECK (palavras_conhecidas >= 0),
    data_avaliacao     TEXT,
    potenciais         TEXT NOT NULL DEFAULT '{}',
    criado_em          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now')),
    atualizado_em      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now')),
    CHECK (meta_hsk > nivel_inicial)
);

CREATE TABLE IF NOT EXISTS sessoes (
    id           TEXT PRIMARY KEY,
    uid          TEXT NOT NULL REFERENCES estudantes(uid) ON DELETE CASCADE,
    data         TEXT NOT NULL,
    hora         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now')),
    tipo         TEXT NOT NULL DEFAULT 'aula'
                 CHECK (tipo IN ('aula', 'revisao', 'autoestudo', 'simulada')),
    duracao_min  INTEGER NOT NULL CHECK (duracao_min BETWEEN 5 AND 480),
    conteudo     TEXT NOT NULL DEFAULT '',
    banda_hsk    INTEGER NOT NULL DEFAULT 1 CHECK (banda_hsk BETWEEN 1 AND 9),
    notas        TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_sessoes_uid_data ON sessoes (uid, data);
CREATE INDEX IF NOT EXISTS idx_sessoes_uid_tipo ON sessoes (uid, tipo);

CREATE TABLE IF NOT EXISTS atividades (
    id           TEXT PRIMARY KEY,
    uid          TEXT NOT NULL REFERENCES estudantes(uid) ON DELETE CASCADE,
    data         TEXT NOT NULL,
    hora         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now')),
    tipo         TEXT NOT NULL DEFAULT 'exercicio'
                 CHECK (tipo IN ('exercicio', 'atividade', 'teste', 'simulada')),
    habilidade   TEXT NOT NULL DEFAULT 'vocabulario'
                 CHECK (habilidade IN ('vocabulario', 'audicao', 'leitura', 'escrita', 'fala')),
    titulo       TEXT NOT NULL DEFAULT '',
    banda_hsk    INTEGER NOT NULL DEFAULT 1 CHECK (banda_hsk BETWEEN 1 AND 9),
    itens        INTEGER NOT NULL CHECK (itens BETWEEN 1 AND 500),
    acertos      INTEGER NOT NULL DEFAULT 0 CHECK (acertos >= 0),
    duracao_min  INTEGER NOT NULL DEFAULT 15 CHECK (duracao_min BETWEEN 0 AND 480),
    notas        TEXT NOT NULL DEFAULT '',
    CHECK (acertos <= itens)
);

CREATE INDEX IF NOT EXISTS idx_atividades_uid_data ON atividades (uid, data);
CREATE INDEX IF NOT EXISTS idx_atividades_uid_habilidade ON atividades (uid, habilidade);
"""

_MIGRATION_2 = """
-- Campos de auditoria para sessões e atividades (quando criadas/alteradas)
ALTER TABLE sessoes ADD COLUMN criado_em TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now'));
ALTER TABLE atividades ADD COLUMN criado_em TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now'));

CREATE TABLE IF NOT EXISTS schema_versoes (
    versao      INTEGER PRIMARY KEY,
    aplicada_em TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now'))
);

INSERT OR IGNORE INTO schema_versoes (versao) VALUES (1);
INSERT OR IGNORE INTO schema_versoes (versao) VALUES (2);
"""


def _coluna_existe(conn: sqlite3.Connection, tabela: str, coluna: str) -> bool:
    colunas = {r[1] for r in conn.execute(f"PRAGMA table_info({tabela})").fetchall()}
    return coluna in colunas


MIGRATIONS: list[tuple[int, str]] = [
    (1, _MIGRATION_1),
    (2, _MIGRATION_2),
]


# --------------------------------------------------------------------------- #
# execução
# --------------------------------------------------------------------------- #
def aplicar_migracoes(conn: sqlite3.Connection) -> int:
    """Aplica as migrações pendentes e retorna a versão atual do schema."""
    versao = conn.execute("PRAGMA user_version").fetchone()[0]
    for numero, sql in MIGRATIONS:
        if numero <= versao:
            continue
        # recuperação para bancos legados criados por SQL manual:
        # a ALTER TABLE da migration 2 só faz sentido se a coluna ainda não existir
        if numero == 2:
            ok_sessoes = _coluna_existe(conn, "sessoes", "criado_em")
            ok_atividades = _coluna_existe(conn, "atividades", "criado_em")
            if ok_sessoes and ok_atividades:
                conn.executescript(sql.replace(
                    "ALTER TABLE sessoes ADD COLUMN criado_em TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now'));", ""
                ).replace(
                    "ALTER TABLE atividades ADD COLUMN criado_em TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now'));", ""
                ))
                conn.execute(f"PRAGMA user_version = {numero}")
                continue
        conn.executescript(sql)
        conn.execute(f"PRAGMA user_version = {numero}")
    conn.commit()
    return conn.execute("PRAGMA user_version").fetchone()[0]


def conectar(caminho: str, check_same_thread: bool = True) -> sqlite3.Connection:
    """Abre a conexão configurada (WAL, foreign keys, timeout)."""
    conn = sqlite3.connect(
        caminho, timeout=10, isolation_level=None, check_same_thread=check_same_thread
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    aplicar_migracoes(conn)
    return conn


def versao_schema(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]