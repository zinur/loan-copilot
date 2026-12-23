# 06 · Exercise · ваша W1 **домашня** лаба

> ⏱ **~60–90 хв · самостійно після вебінару** · не на живому занятті
> 🤖 **Vibe-code OK** — Claude Code / Cursor / Windsurf або будь-який інший асистент. Реалізувати можна кодом з нуля або на low-code платформі на ваш вибір; критерій прийому — поведінка, описана нижче.
> 🎯 Мета: власноруч пройти шлях від теорії до робочого коду, щоб вміти пояснити й захистити архітектурне рішення.

> **Track B (опційно).** Обов'язкова частина воркшопу — Track A (`architect_task.md`). Ця лаба — для тих, хто хоче код.

## Learning objective

Самостійно побудувати наступного agent'а — **ContractAgent** (поряд із 4
реалізованими в W1) — та інтегрувати його у Orchestrator. Перевірити ваше розуміння паттерну.

## Prerequisites

Усі попередні steps W1.

## Завдання

### 1. Додайте `ContractAgent`

Створіть файл `src/contract_agent.py`. Agent має:

- Отримувати `Application` з `decision=="approve"` та `rate_apr`.
- Генерувати текст контракту за template (не викликайте LLM для
  форматування таблиці — це робить детермінований template: Jinja або
  Python `str.format`; Jinja не входить у `requirements.txt`, додайте за потреби).
- Повертати `AgentResponse` з `next_action="handoff"`,
  `handoff_to="ComplianceAgent"` (це запит до Orchestrator; сам specialist ComplianceAgent не викликає), `data={"contract_text": "..."}`.

### 2. Розширте `route()` в `orchestrator.py`

Додайте перехід: після `Underwriter`, якщо `decision=="approve"` і
немає `contract_text` у state — передавайте на `ContractAgent`.

Для цього потрібні ще дві зміни, без яких flow зациклиться (route
щоразу вважатиме, що договору немає):

- додайте поле `contract_text: str | None = None` у `Application`
  (`common/schemas.py`);
- у `_apply_changes` (`orchestrator.py`) додайте обробку ключа
  `contract_text` з `AgentResponse.data`, як для `decision` і `rate_apr`;
- зареєструйте `ContractAgent` у `AGENT_REGISTRY`.

### 3. Додайте refusal pattern

У `IntakeAgent` зараз є refusal на питання про ставки. **Додайте
refusal для питання «а чи схвалите мені кредит?»** — Intake не має
відповідати ні «так», ні «ні», лише перенаправити.

### 4. Напишіть 3 unit tests для `route()`

Створіть `module_1_agents/tests/test_routing.py` (папки `tests/` у репо ще
немає; додайте також `tests/__init__.py`, якщо pytest не бачить пакет):

- test_empty_state → `IntakeAgent` (візьміть копію `SAMPLE_APPLICATION`
  і зробіть `applicant.full_name` порожнім)
- test_kyc_failed → `None` (flow припиняється)
- test_full_approval_path → `run_flow(SAMPLE_APPLICATION)` викликає
  агентів у порядку KYC → CreditHistory → Underwriter → Contract, а в
  фінальному стані заповнений `contract_text`

### 5. (Bonus) Логування audit trail

Додайте у Orchestrator decorator, що пише кожен state transition у
файл `audit.jsonl`:

```
{"ts": "2026-...", "from": "IntakeAgent", "to": "KYCAgent", "app_id": "LC-..."}
```

Такий файл дає журнал переходів для аудиту.

## Критерії прийому

- [ ] `python -m module_1_agents.src.orchestrator` проходить full flow
      до `ContractAgent`
- [ ] `python -m pytest module_1_agents/tests/` — 3 passing tests
      (потрібен `pytest`: `pip install pytest`)
- [ ] `IntakeAgent` відмовляється робити pre-approval
- [ ] (bonus) `audit.jsonl` створюється та заповнюється

## Якщо застрягли

**Застрягли на prompt engineering для ContractAgent?** Не вживайте LLM
для табличного форматування. Використайте Python template:

```python
CONTRACT_TEMPLATE = """\
КРЕДИТНИЙ ДОГОВІР №{app_id}
Позичальник: {full_name}
Сума: {amount:,.2f} грн
Термін: {term_months} міс
Ставка (APR): {rate_apr}%
Дата: {date}
"""
```

LLM — лише для вступних формулювань, якщо потрібні. Деталі — Python.

**Застрягли на routing?** Пам'ятайте: кожен if у `route()` — на
власному рядку. Якщо вам треба `and`/`or` з 3+ умов — щось не так зі
schema. Додайте comp'уте property у `Application`.

## Коли готово

Переходьте до [Module 2 · Grounding](../module_2_grounding/README.md).
Там підключимо реальні tools (credit history, KYC) та LLM Gateway замість
прямих викликів.
