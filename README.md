# Analytics Dashboard — Performance de Estudo

Dashboard de **performance de estudo** que acompanha aulas, atividades, exercícios
e testes, compara o que **foi previsto**, o que está **projetado** e o **potencial
máximo** de desenvolvimento ao longo do tempo, com um painel de análise
(desempenho, consistência, riscos, recomendações e plano semanal).

As métricas do **ensino de chinês (HSK 3.0)** são usadas apenas como **escala de
referência** para traduzir horas de estudo em níveis, datas e metas — o projeto
não é um aplicativo para estudar mandarim.

## Funcionalidades

- **Resumo de performance**: aulas, atividades, exercícios, testes, simulados,
  horas de estudo, desempenho médio e nível estimado.
- **Projeção em três curvas**: previsto (meta semanal), projetado (ritmo real
  ajustado por desempenho e consistência) e potencial máximo (teto até a
  data-meta).
- **Painel de análise**: desempenho por tipo de estudo (Vocabulário, Audição,
  Leitura, Escrita, Fala), tendência, consistência (dias ativos nos últimos
  28 dias, sequência), pontos fortes, riscos e recomendações.
- **Previsão de níveis** e **plano semanal sugerido** (tempo redistribuído para
  os tipos de estudo com pior desempenho).
- **Registro** de sessões (aula, revisão, autoestudo, simulada), atividades
  (exercício, atividade, teste, simulada) e perfil (meta semanal, nível-alvo,
  vocabulário dominado, tetos de desenvolvimento).
- **Dados de demonstração** (12 semanas) para explorar o dashboard.

## Escala de referência (HSK 3.0)

- 9 bandas em 3 estágios: Elementar (1–3), Intermediário (4–6), Avançado (7–9).
- 11.092 palavras, 3.000 caracteres e 572 estruturas gramaticais no total.
- Horas cumulativas de referência: 60 h (banda 1) até 2.200 h (banda 9,
  alinhado ao FSI Categoria IV para mandarim).

## Como rodar

```bash
pip install -r requirements.txt
uvicorn App.main:app --reload
```

Acesse `http://localhost:8000` para o dashboard e `http://localhost:8000/docs`
para a documentação interativa da API.

### Docker

```bash
docker compose up --build
```

## API

| Método     | Rota                      | Descrição                                                                                                        |
| ---------- | ------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| GET        | `/api/health`             | Status + estatísticas do banco (tamanho, contagens, integridade)                                                 |
| GET        | `/api/dashboard`          | Painel completo (resumo, projeção, análise)                                                                      |
| GET        | `/api/projecao`           | Curvas previsto × projetado × potencial máximo                                                                   |
| GET        | `/api/analise`            | Desempenho, consistência, diagnóstico e plano                                                                    |
| GET        | `/api/resumo`             | Totais de aulas, atividades, exercícios e horas                                                                  |
| GET        | `/api/referencia`         | Escala de referência HSK 3.0                                                                                     |
| GET / PUT  | `/api/perfil`             | Consultar / atualizar perfil                                                                                     |
| POST       | `/api/perfil/vocabulario` | Registrar vocabulário dominado                                                                                   |
| GET / POST | `/api/sessoes`            | Listar (filtros `data_inicio`, `data_fim`, `tipo`, `limite`, `deslocamento`) / registrar sessão                  |
| DELETE     | `/api/sessoes/{id}`       | Remover sessão                                                                                                   |
| GET        | `/api/sessoes/total`      | Total de sessões do estudante                                                                                    |
| GET / POST | `/api/atividades`         | Listar (filtros `data_inicio`, `data_fim`, `tipo`, `habilidade`, `limite`, `deslocamento`) / registrar atividade |
| DELETE     | `/api/atividades/{id}`    | Remover atividade                                                                                                |
| GET        | `/api/atividades/total`   | Total de atividades do estudante                                                                                 |
| GET        | `/api/vocabulario`        | Progresso de vocabulário vs. previsto                                                                            |
| POST       | `/api/demo`               | Popular 12 semanas de dados de exemplo                                                                           |
| POST       | `/api/reset`              | Apagar os registros do estudante                                                                                 |

Parâmetros opcionais: `uid` (identificador do estudante, padrão `default`) e
`data` (data de referência para a projeção, formato `AAAA-MM-DD`).

## Banco de dados

SQLite em arquivo (`App/data/dashboard.db`; caminho configurável por `DB_PATH`).

| Tabela           | Conteúdo                                                                  |
| ---------------- | ------------------------------------------------------------------------- |
| `estudantes`     | Perfil por `uid` (PK), com `CHECK` de faixas e `meta_hsk > nivel_inicial` |
| `sessoes`        | Aulas/sessões, FK `uid` → `estudantes` (`ON DELETE CASCADE`)              |
| `atividades`     | Exercícios/atividades/testes, FK `uid` e `CHECK acertos <= itens`         |
| `schema_versoes` | Histórico das migrações aplicadas                                         |

- WAL + `foreign_keys` + `busy_timeout`: leituras não bloqueiam escritas e
  múltiplos processos podem compartilhar o arquivo.
- Transações `BEGIN IMMEDIATE` para operações compostas (ex.: `/api/demo` grava
  perfil + sessões + atividades de uma vez).
- Índices em `(uid, data)`, `(uid, tipo)` e `(uid, habilidade)`.
- Migrações versionadas (`PRAGMA user_version`, em `App/services/migrations.py`).
- Importação do antigo JSON: `python -m App.services.migrate_json`.

## Estrutura

```
App/
  main.py                   API FastAPI + entrega do dashboard
  config/benchmarks.py      Escala de referência HSK 3.0
  models/learning.py        Modelos Pydantic (perfil, sessão, atividade)
  services/projection.py    Motor de performance, projeção e análise
  services/storage.py       Store SQLite (transações, filtros, estatísticas)
  services/migrations.py    Schema e migrações versionadas
  services/migrate_json.py  Importador do antigo store.json
  static/                   Dashboard web (index.html, style.css, app.js)
  data/                     Banco SQLite local (ignorado no git)
tests/                      Testes (pytest)
```

## Testes

```bash
pytest -q
```
