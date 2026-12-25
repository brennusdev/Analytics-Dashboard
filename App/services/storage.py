"""
storage.py

Persistência simples em arquivo JSON (sem dependência de banco de dados).

Estrutura:
    App/data/store.json
        { "profiles": {"<uid>": {...}}, "sessions": {"<uid>": [...]}, "activities": {"<uid>": [...]} }

Cada estudante é identificado por um `uid` (ex.: "default" ou o usuário do sistema).
"""

from __future__ import annotations

import json
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DEFAULT_STORE = DATA_DIR / "store.json"

_lock = threading.Lock()


def _novo_estudante() -> dict[str, Any]:
    return {"perfil": None, "sessions": [], "activities": []}


class Store:
    """Repositório JSON thread-safe para perfis, sessões e atividades."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else DEFAULT_STORE
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write({"estudantes": {}})

    # ------------------------- utilitários internos -------------------------
    def _read(self) -> dict[str, Any]:
        try:
            with self.path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (FileNotFoundError, json.JSONDecodeError):
            data = {"estudantes": {}}
        data.setdefault("estudantes", {})
        return data

    def _write(self, data: dict[str, Any]) -> None:
        tmp = self.path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2, default=str)
        tmp.replace(self.path)

    def _bucket(self, data: dict[str, Any], uid: str) -> dict[str, Any]:
        return data["estudantes"].setdefault(uid, _novo_estudante())

    # ------------------------------ perfis ---------------------------------
    def get_profile(self, uid: str) -> dict[str, Any] | None:
        with _lock:
            return self._bucket(self._read(), uid)["perfil"]

    def save_profile(self, uid: str, payload: dict[str, Any]) -> dict[str, Any]:
        with _lock:
            data = self._read()
            self._bucket(data, uid)["perfil"] = payload
            self._write(data)
            return payload

    # ------------------------------ sessões ---------------------------------
    def list_sessions(self, uid: str) -> list[dict[str, Any]]:
        with _lock:
            return list(self._bucket(self._read(), uid)["sessions"])

    def add_session(self, uid: str, payload: dict[str, Any]) -> dict[str, Any]:
        with _lock:
            data = self._read()
            bucket = self._bucket(data, uid)
            bucket["sessions"].append(payload)
            self._write(data)
            return payload

    def delete_session(self, uid: str, session_id: str) -> bool:
        with _lock:
            data = self._read()
            bucket = self._bucket(data, uid)
            antes = len(bucket["sessions"])
            bucket["sessions"] = [s for s in bucket["sessions"] if s.get("id") != session_id]
            self._write(data)
            return len(bucket["sessions"]) < antes

    # ----------------------------- atividades -------------------------------
    def list_activities(self, uid: str) -> list[dict[str, Any]]:
        with _lock:
            return list(self._bucket(self._read(), uid)["activities"])

    def add_activity(self, uid: str, payload: dict[str, Any]) -> dict[str, Any]:
        with _lock:
            data = self._read()
            bucket = self._bucket(data, uid)
            bucket["activities"].append(payload)
            self._write(data)
            return payload

    def delete_activity(self, uid: str, activity_id: str) -> bool:
        with _lock:
            data = self._read()
            bucket = self._bucket(data, uid)
            antes = len(bucket["activities"])
            bucket["activities"] = [a for a in bucket["activities"] if a.get("id") != activity_id]
            self._write(data)
            return len(bucket["activities"]) < antes


def hoje() -> date:
    return date.today()


def agora() -> datetime:
    return datetime.now()
