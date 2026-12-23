# Loan Copilot · Workshop code

Repository для 4-тижневого воркшопу **AI-архітектор у фінансах**. Супроводжує слайд-deck воркшопу (`Loan_Copilot_Workshop.pptx`).

## Що ви побудуєте

Chat-first copilot для consumer loan: `intake → KYC → credit history (УБКІ) → decision →
contract → e-sign`. Проєктується з орієнтиром на вимоги НБУ та EU AI Act (для українського банку Акт — орієнтир, а не пряма
вимога; кредитний скоринг належить до high-risk, Annex III 5(b)), має витримувати нічний трафік
і не галюцинувати ставки.

## Модулі

| Модуль | Тема | Коли | Статус |
|--------|------|------|--------|
| [module_1_agents](./module_1_agents/README.md) | Agent topology · orchestrator + specialists (у коді W1 — 4 workers) | Webinar 1 | ✓ |
| [module_2_grounding](./module_2_grounding/README.md) | RAG · tools · LLM gateway | Webinar 2 | ✓ |
| [module_3_workflows](./module_3_workflows/README.md) | Durable workflows · HITL · pause/resume | Webinar 3 | ✓ |
| [module_4_production](./module_4_production/README.md) | Eval · observability · cost · security | Webinar 4 | ✓ |

Кожен модуль — набір `.md` файлів з наративом + runnable Python snippets.
Читайте по порядку: `01-*.md`, `02-*.md`, ...

## Як запустити

### 1. Environment

Потрібен **Python 3.11+**.

```bash
cd loan-copilot
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Secrets

```bash
cp .env.example .env
# Відредагуйте .env — додайте один з:
#   OPENAI_API_KEY=sk-...
#   ANTHROPIC_API_KEY=sk-ant-...
```

Для демо-коду достатньо однієї моделі. LLM Gateway (common/llm_gateway.py)
автоматично підбере те, що знайде.

### 3. Запуск прикладів

```bash
python -m module_1_agents.src.intake_agent          # пряме виконання
python -m module_1_agents.src.orchestrator           # full flow
```

Усі приклади **самодостатні** — не потребують бази даних чи
додаткового інфра. Моковані дані у `common/scenario_data/`.

## Структура

```
loan-copilot/
├── README.md                       <- ви тут
├── requirements.txt
├── .env.example
├── pyproject.toml
├── common/                         <- shared code між модулями
│   ├── schemas.py                  <- Pydantic моделі домену
│   ├── llm_gateway.py              <- тонкий wrapper
│   └── scenario_data/              <- mock клієнт, кредитна історія (УБКІ), SOP (Standard Operating Procedure)
├── module_1_agents/
│   ├── README.md
│   ├── 01-why-split.md
│   ├── 02-roles-and-contracts.md
│   ├── 03-first-agent.md
│   ├── 04-orchestrator.md
│   ├── 05-codemie.md
│   ├── 06-exercise.md
│   └── src/
├── module_2_grounding/
│   ├── README.md
│   ├── 02-rag-tuning-lab.md
│   ├── 03-exercise.md              <- лаба W2 (Consent Gate + RAG)
│   ├── data/policies/
│   ├── src/
│   └── tests/
├── module_3_workflows/
│   ├── README.md
│   ├── 01-durable-workflows-lab.md <- лаба W3 (LangGraph FSM + Saga)
│   ├── 02-exercise.md              <- завдання W3
│   ├── src/
│   └── tests/
└── module_4_production/
    ├── README.md
    ├── 01-eval-and-observability-lab.md <- лаба W4 (RAGAS + Langfuse)
    ├── 02-exercise.md              <- завдання W4
    ├── data/
    ├── docker/
    ├── src/
    └── tests/
```

## Філософія коду

- **Короткі snippets.** Жоден приклад > 60 рядків. Довгий код → погане
  навчання.
- **Pydantic скрізь.** I/O контракти — закон. Без них multi-agent систему
  неможливо тестувати.
- **Моковані tools.** Не чіпаємо справжні credit history, НБУ, e-sign. Усі
  зовнішні виклики — у `common/scenario_data/`.
- **One LLM per module.** Не вибираємо між 10 моделями на кожному step.
  LLM Gateway задає абстракцію — конкретні моделі деталі.

## Ліцензія

Приватний learning repository. Код можна копіювати у власні проекти.
