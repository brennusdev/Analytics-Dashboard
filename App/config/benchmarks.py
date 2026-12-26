"""
benchmarks.py

Escala de referência (métricas do ensino de chinês) usada para medir performance
de estudo. NÃO é um currículo de mandarim: são apenas os parâmetros de
benchmark (bandas, vocabulário, horas) que o motor de projeção utiliza.

Fontes:
- HSK 3.0 (2021): 9 bandas em 3 estágios (Elementar 1-3, Intermediário 4-6,
  Avançado 7-9), com 11.092 palavras acumuladas, 3.000 caracteres e 572
  estruturas gramaticais (DigMandarin / New HSK).
- HSK 2.0 (6 níveis): HSK 1 = 150 palavras ... HSK 6 = 5.000 palavras.
- FSI (Foreign Service Institute): mandarim é Categoria IV (~2.200 horas para
  proficiência avançada).
- HSK 2: projeto para 80-120 horas de estudo (Confucius Institute).
"""

# Tipos de esforço de estudo usados para medir performance (total e por tipo).
STUDY_TYPES = {
    "vocabulario": ("Vocabulário", 0.30),
    "audicao": ("Audição", 0.25),
    "leitura": ("Leitura", 0.20),
    "escrita": ("Escrita", 0.15),
    "fala": ("Fala", 0.10),
}

SKILL_WEIGHTS = {k: v[1] for k, v in STUDY_TYPES.items()}
SKILLS = list(SKILL_WEIGHTS.keys())
SKILL_LABELS = {k: v[0] for k, v in STUDY_TYPES.items()}

# Horas cumulativas de estudo recomendadas para alcançar cada banda HSK 3.0
# (partindo do zero).Valores estimados a partir dos benchmarks de mercado
# (manuais de escolas de mandarim e FSI Categoria IV).
HSK3_LEVELS = [
    {
        "level": 1,
        "stage": "Elementar",
        "words": 500,
        "characters": 300,
        "syllables": 269,
        "grammar": 48,
        "hours": 60,
        "cefr": "A1",
        "legacy_hsk": "HSK 1-2 (2.0)",
    },
    {
        "level": 2,
        "stage": "Elementar",
        "words": 1272,
        "characters": 600,
        "syllables": 468,
        "grammar": 129,
        "hours": 150,
        "cefr": "A2",
        "legacy_hsk": "HSK 2-3 (2.0)",
    },
    {
        "level": 3,
        "stage": "Elementar",
        "words": 2245,
        "characters": 900,
        "syllables": 608,
        "grammar": 210,
        "hours": 300,
        "cefr": "B1",
        "legacy_hsk": "HSK 3-4 (2.0)",
    },
    {
        "level": 4,
        "stage": "Intermediário",
        "words": 3245,
        "characters": 1200,
        "syllables": 724,
        "grammar": 286,
        "hours": 480,
        "cefr": "B1+",
        "legacy_hsk": "HSK 4 (2.0)",
    },
    {
        "level": 5,
        "stage": "Intermediário",
        "words": 4316,
        "characters": 1500,
        "syllables": 822,
        "grammar": 357,
        "hours": 700,
        "cefr": "B2",
        "legacy_hsk": "HSK 5 (2.0)",
    },
    {
        "level": 6,
        "stage": "Intermediário",
        "words": 5456,
        "characters": 1800,
        "syllables": 908,
        "grammar": 424,
        "hours": 950,
        "cefr": "B2+",
        "legacy_hsk": "HSK 6 (2.0)",
    },
    {
        "level": 7,
        "stage": "Avançado",
        "words": 7300,
        "characters": 2200,
        "syllables": 1000,
        "grammar": 500,
        "hours": 1400,
        "cefr": "C1",
        "legacy_hsk": "HSK 7-9 (3.0)",
    },
    {
        "level": 8,
        "stage": "Avançado",
        "words": 9200,
        "characters": 2600,
        "syllables": 1060,
        "grammar": 540,
        "hours": 1800,
        "cefr": "C1+",
        "legacy_hsk": "HSK 7-9 (3.0)",
    },
    {
        "level": 9,
        "stage": "Avançado",
        "words": 11092,
        "characters": 3000,
        "syllables": 1110,
        "grammar": 572,
        "hours": 2200,
        "cefr": "C2",
        "legacy_hsk": "HSK 7-9 (3.0)",
    },
]

TOTAL_WORDS = HSK3_LEVELS[-1]["words"]
TOTAL_HOURS_HSK9 = HSK3_LEVELS[-1]["hours"]
FSI_CATEGORY_IV_HOURS = 2200

# Fatores de ajuste usados na projeção:
# - atividade menor que 0.75 do previsto => curva "em risco" (desempenho cai).
# - atividade maior/igual a 1.5 do previsto => aceleração parcial (não linear).
RISK_FACTOR = 0.75
OVERRUN_FACTOR = 1.5
RETENTION_RISK = 0.30  # perda de retenção por baixa atividade
MAX_ACCELERATION = 1.4  # teto de ganho por sobredesempenho
REVIEW_RATIO = 0.30  # parte do estudo semanal recomendada para revisão
