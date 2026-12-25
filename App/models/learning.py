"""
Modelos de dados do acompanhamento de aprendizado de chinês (HSK).

Define as entidades persistidas (perfil, sessão de aula, atividade) e os
modelos de entrada/saída da API.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class LearnerProfile(BaseModel):
    """Perfil do estudante de chinês."""

    nome: str = Field(default="Estudante", description="Nome do estudante")
    iniciou_em: date = Field(default_factory=date.today, description="Data de início dos estudos")
    meta_hsk: int = Field(default=4, ge=1, le=9, description="Banda HSK 3.0 desejada (1-9)")
    nivel_inicial: int = Field(default=0, ge=0, le=9, description="Banda HSK já concluída")
    minutos_semana: int = Field(
        default=180, ge=30, le=1800, description="Meta semanal de estudo em minutos"
    )
    horas_por_aula: float = Field(default=1.0, gt=0, le=4, description="Duração média da aula")
    palavras_conhecidas: int = Field(
        default=0, ge=0, description="Vocabulário conhecido (estimativa / teste)"
    )
    data_avaliacao: Optional[date] = Field(
        default=None, description="Data da última avaliação de vocabulário"
    )
    potenciais: dict[str, int] = Field(
        default_factory=dict,
        description="Potencial máximo (0-100) por habilidade: vocabulario, audicao, leitura, escrita, fala",
    )

    @field_validator("potenciais")
    @classmethod
    def _potenciais_validos(cls, value: dict[str, int]) -> dict[str, int]:
        validos = {"vocabulario", "audicao", "leitura", "escrita", "fala"}
        for chave, nota in value.items():
            if chave not in validos:
                raise ValueError(f"Habilidade inválida: {chave}")
            if not 0 <= nota <= 100:
                raise ValueError("O potencial deve estar entre 0 e 100.")
        return value

    @model_validator(mode="after")
    def _meta_maior_que_inicial(self) -> "LearnerProfile":
        if self.meta_hsk <= self.nivel_inicial:
            raise ValueError("A meta HSK deve ser maior que o nível inicial.")
        return self


class SessionIn(BaseModel):
    """Registro de uma aula ou sessão de estudo."""

    data: date = Field(default_factory=date.today)
    tipo: str = Field(default="aula", description="aula | revisao | autoestudo | simulada")
    duracao_min: int = Field(ge=5, le=480, description="Duração em minutos")
    conteudo: str = Field(default="", max_length=240)
    banda_hsk: int = Field(default=1, ge=1, le=9)
    notas: str = Field(default="", max_length=500)


class ActivityIn(BaseModel):
    """Registro de atividade, exercício ou teste."""

    data: date = Field(default_factory=date.today)
    tipo: str = Field(default="exercicio", description="exercicio | atividade | teste | simulada")
    habilidade: str = Field(default="vocabulario", description="vocabulario | audicao | leitura | escrita | fala")
    titulo: str = Field(default="", max_length=240)
    banda_hsk: int = Field(default=1, ge=1, le=9)
    itens: int = Field(default=10, ge=1, le=500, description="Número de itens/questões")
    acertos: int = Field(default=0, ge=0, le=500)
    duracao_min: int = Field(default=15, ge=0, le=480)
    notas: str = Field(default="", max_length=500)

    @field_validator("habilidade")
    @classmethod
    def _habilidade_valida(cls, value: str) -> str:
        if value not in {"vocabulario", "audicao", "leitura", "escrita", "fala"}:
            raise ValueError("Habilidade inválida.")
        return value

    @field_validator("tipo")
    @classmethod
    def _tipo_valido(cls, value: str) -> str:
        if value not in {"exercicio", "atividade", "teste", "simulada"}:
            raise ValueError("Tipo de atividade inválido.")
        return value


class WordAssessmentIn(BaseModel):
    """Resultado de um teste de vocabulário."""

    palavras_conhecidas: int = Field(ge=0)
    data: Optional[date] = None


class SessionOut(SessionIn):
    id: str
    hora: datetime


class ActivityOut(ActivityIn):
    id: str
    hora: datetime
    percentual: float = Field(ge=0, le=100)
