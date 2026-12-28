"""
migrate_json.py

Importa os dados do antigo banco JSON (`App/data/store.json`) para o SQLite.

Uso:
    python -m App.services.migrate_json [--json App/data/store.json] [--db App/data/dashboard.db]

Formato antigo:
    {"estudantes": {"<uid>": {"perfil": {...}, "sessions": [...], "activities": [...]}}}
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from App.services.storage import DEFAULT_DB, DATA_DIR, Store


def carregar_json(caminho: Path) -> dict[str, Any]:
    with caminho.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def migrar(origem: Path, destino: Path) -> dict[str, int]:
    """Importa o JSON para o SQLite. Retorna contagem de registros migrados."""
    dados = carregar_json(origem)
    estudantes = dados.get("estudantes", {})
    store = Store(destino)
    total = {"estudantes": 0, "sessoes": 0, "atividades": 0}
    try:
        for uid, bucket in estudantes.items():
            perfil = bucket.get("perfil")
            sessoes = bucket.get("sessions", []) or []
            atividades = bucket.get("activities", []) or []
            if perfil:
                store.save_profile(uid, perfil)
            for sessao in sessoes:
                store.add_session(uid, sessao)
            for atividade in atividades:
                store.add_activity(uid, atividade)
            total["estudantes"] += 1
            total["sessoes"] += len(sessoes)
            total["atividades"] += len(atividades)
    finally:
        store.close()
    return total


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Migra store.json para SQLite.")
    parser.add_argument("--json", dest="json_path", default=str(DATA_DIR / "store.json"))
    parser.add_argument("--db", dest="db_path", default=str(DEFAULT_DB))
    args = parser.parse_args(argv)

    origem = Path(args.json_path)
    if not origem.exists():
        print(f"Arquivo não encontrado: {origem}")
        return 1
    resultado = migrar(origem, Path(args.db_path))
    print(
        f"Migracao concluida: {resultado['estudantes']} estudante(s), "
        f"{resultado['sessoes']} sessao(oes), {resultado['atividades']} atividade(s) "
        f"para {args.db_path}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())