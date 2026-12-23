"""Orchestrator · supervisor pattern · deterministic routing.

Містить 4 agent'и W1: Intake, KYC, CreditHistory, Underwriter.
ContractAgent + Compliance додаєте у вправі 06-exercise.

Запуск демо з моками (без LLM):
    python -m module_1_agents.src.orchestrator

Ті самі 3 mock-кейси, але з LLM (потрібен .env):
    python -m module_1_agents.src.orchestrator --llm
      · LLM витягує заявку з вільного тексту клієнта (замість seed-даних)
      · LLM обирає наступного agent'а (routing); відповідь звіряється з
        детермінованим route() — розбіжність логується й береться route()

Запуск з LLM-Intake (чат з клієнтом, потім детермінований flow):
    python -m module_1_agents.src.orchestrator --live

У mock-режимі intake симулюється seed-даними, щоб побачити повний flow
автоматично. У --live режимі Intake — справжній LLM (потрібен .env).
KYC / CreditHistory / Underwriter і routing лишаються детермінованими.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Callable

from common.scenario_data import MOCK_CREDIT_SCORES, MOCK_KYC_RESULTS, SAMPLE_APPLICATION
from common.schemas import AgentResponse, Application


# ────────────────────────────── routing ──────────────────────────────


def _intake_complete(state: Application) -> bool:
    """Усі обов'язкові поля заповнені."""
    a = state.applicant
    return bool(a.full_name and a.tax_id and a.phone and a.monthly_income)


def route(state: Application) -> str | None:
    """Deterministic routing · повертає ім'я наступного agent'а, або None."""
    if not _intake_complete(state):
        return "IntakeAgent"
    if state.kyc_passed is None:
        return "KYCAgent"
    if not state.kyc_passed:
        return None  # відмова — KYC fail
    if state.credit_score is None:
        return "CreditHistoryAgent"
    if state.decision is None:
        return "UnderwriterAgent"
    return None  # final


# ──────────────────────────── agent stubs ────────────────────────────
#
# У W1 ми не підключаємо реальні credit history/KYC APIs — це робота W2.
# Тут мокнуті виклики для демонстрації flow.


def kyc_agent(state: Application, user_msg: str) -> AgentResponse:
    """KYC check — викликає мокнутий KYC API."""
    result = MOCK_KYC_RESULTS.get(
        state.applicant.tax_id, {"passed": False, "sanctions": False, "pep": False}
    )
    msg = (
        "KYC passed · identity confirmed"
        if result["passed"]
        else "KYC failed · " + ("sanctions hit" if result["sanctions"] else "data mismatch")
    )
    return AgentResponse(
        agent="KYCAgent",
        content=msg,
        next_action="handoff" if result["passed"] else "escalate",
        handoff_to="CreditHistoryAgent" if result["passed"] else None,
        data={"kyc_passed": result["passed"]},
    )


def credit_history_agent(state: Application, user_msg: str) -> AgentResponse:
    """Credit history pull — мокнуте FICO-подібне число."""
    score = MOCK_CREDIT_SCORES.get(state.applicant.tax_id, 600)
    return AgentResponse(
        agent="CreditHistoryAgent",
        content=f"Credit score отримано: {score}",
        next_action="handoff",
        handoff_to="UnderwriterAgent",
        data={"credit_score": score},
    )


MONTHLY_RATE = Decimal("0.015")  # місячна ставка для розрахунку платежу; фіксована для демо

# Політика Underwriter (по порядку; перше співпадіння). Та сама, що в
# `codemie_demo/ws_underwriter.prompt.md`. Пороги й ставки — ілюстративні
# (модельне припущення для demo), не реальна політика банку.
#   (min_score, max_pti, decision, rate_apr)
POLICY: list[tuple[int, Decimal, str, Decimal]] = [
    (750, Decimal("0.35"), "approve", Decimal("15.9")),
    (650, Decimal("0.45"), "approve", Decimal("18.5")),
    (550, Decimal("0.50"), "manual_review", Decimal("24.0")),
]


def _monthly_payment(amount: Decimal, term_months: int) -> Decimal:
    """Ануїтетний платіж: amount * r(1+r)^n / ((1+r)^n - 1)."""
    growth = (1 + MONTHLY_RATE) ** term_months
    return amount * MONTHLY_RATE * growth / (growth - 1)


def underwriter_agent(state: Application, user_msg: str) -> AgentResponse:
    """Policy decision за таблицею POLICY (детермінована математика, НЕ LLM).

    Рахує PTI = ануїтетний платіж / дохід і застосовує перше правило, що
    співпало. У W1 Underwriter заодно повертає `rate_apr` з таблиці; окремий
    агент Pricing (ставка й графік платежів за tier) відокремлюється пізніше
    (див. вправу в 04-orchestrator.md). У W2 LLM може лише пояснювати
    рішення з опорою на SOP (Standard Operating Procedure), але не
    приймати його.
    """
    score = state.credit_score or 0
    income = state.applicant.monthly_income
    payment = _monthly_payment(state.request.amount, state.request.term_months)
    pti = payment / income if income else Decimal("99")

    decision, rate, rule = "decline", None, 4
    if pti > 1:
        decision, rule = "manual_review", 0  # PTI > 1.0 — підозра на помилку розрахунку
    else:
        for i, (min_score, max_pti, dec, apr) in enumerate(POLICY, start=1):
            if score >= min_score and pti <= max_pti:
                decision, rate, rule = dec, apr, i
                break

    text = f"Decision: {decision}" + (f", APR {rate}%" if rate else "") + f" (PTI {pti:.2f}, rule {rule})"
    return AgentResponse(
        agent="UnderwriterAgent",
        content=text,
        next_action="done",
        data={"decision": decision, "rate_apr": rate},
    )


def intake_agent_mock(state: Application, user_msg: str) -> AgentResponse:
    """У demo seed'имо intake вже заповненим. Справжній REPL — у intake_agent.py."""
    return AgentResponse(
        agent="IntakeAgent",
        content="Intake already seeded in demo.",
        next_action="handoff",
        handoff_to="KYCAgent",
    )


AGENT_REGISTRY: dict[str, Callable[[Application, str], AgentResponse]] = {
    "IntakeAgent": intake_agent_mock,
    "KYCAgent": kyc_agent,
    "CreditHistoryAgent": credit_history_agent,
    "UnderwriterAgent": underwriter_agent,
}


# ────────────────────────── orchestrator loop ──────────────────────────


def _apply_changes(state: Application, data: dict) -> Application:
    """Застосувати AgentResponse.data до Application."""
    if not data:
        return state
    update: dict = {}
    if "kyc_passed" in data:
        update["kyc_passed"] = data["kyc_passed"]
    if "credit_score" in data:
        update["credit_score"] = data["credit_score"]
    if "decision" in data:
        update["decision"] = data["decision"]
    if "rate_apr" in data:
        update["rate_apr"] = data["rate_apr"]
    return state.model_copy(update=update)


@dataclass
class StepLog:
    agent: str
    content: str
    next_action: str


def run_flow(initial: Application, verbose: bool = True) -> tuple[Application, list[StepLog]]:
    """Прокручує весь flow від поточного стану до terminal."""
    state = initial
    log: list[StepLog] = []

    while True:
        next_agent = route(state)
        if next_agent is None:
            if verbose:
                print(f"[Orchestrator] flow terminated · state.decision={state.decision}")
            break

        if verbose:
            print(f"\n[Orchestrator] → {next_agent}")

        handler = AGENT_REGISTRY[next_agent]
        response = handler(state, user_msg="")
        state = _apply_changes(state, response.data)

        if verbose:
            print(f"  {response.agent}: {response.content}")

        log.append(StepLog(response.agent, response.content, response.next_action))

        if response.next_action == "escalate":
            if verbose:
                print("[Orchestrator] escalation · flow terminated")
            break

    return state, log


# ─────────────────────────── live (LLM Intake) ───────────────────────────


def _application_from_intake(collected: dict) -> Application:
    """Зібрані Intake'ом поля → Application (Pydantic валідує типи й межі)."""
    return Application(
        application_id="APP-LIVE",
        applicant={
            "full_name": collected["full_name"],
            "tax_id": str(collected["tax_id"]),
            "phone": collected["phone"],
            "email": collected.get("email"),
            "monthly_income": collected["monthly_income"],
        },
        request={
            "amount": collected["amount"],
            "term_months": collected["term_months"],
            "purpose": collected["purpose"],
        },
    )


def _live() -> None:
    """LLM Intake (чат) → детермінований flow KYC → Credit → Underwriter."""
    import json

    from module_1_agents.src.intake_agent import intake_turn  # lazy: потрібен .env

    print("Loan Copilot · live. LLM збирає заявку; решта — детерміновано. 'exit' для виходу.\n")
    history: list[dict] = []
    while True:
        try:
            user = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if user.lower() in {"exit", "quit", ":q"}:
            return
        if not user:
            continue
        resp = intake_turn(user, {}, history)
        history += [
            {"role": "user", "content": user},
            {"role": "assistant", "content": resp.content},
        ]
        if resp.next_action != "handoff":
            print(f"\nAgent: {resp.content}\n")
            continue
        print(f"\n[IntakeAgent] collected: {json.dumps(resp.data['intake'], ensure_ascii=False)}")
        try:
            app = _application_from_intake(resp.data["intake"])
        except Exception as e:  # LLM віддав некоректні дані — контракт не пропускає
            print(f"[Orchestrator] intake дані не пройшли валідацію: {e}\n")
            history.append({"role": "user", "content": f"Помилка валідації: {e}. Уточни у клієнта."})
            continue
        final, _ = run_flow(app)
        print(f"\nFinal: decision={final.decision} rate_apr={final.rate_apr}")
        return


# ───────────────────── LLM на mock-кейсах (--llm) ─────────────────────

ALLOWED_AGENTS = ["IntakeAgent", "KYCAgent", "CreditHistoryAgent", "UnderwriterAgent", "DONE"]

EXTRACT_SYSTEM = (
    "Витягни поля заявки з повідомлення клієнта. Поверни ТІЛЬКИ JSON з ключами: "
    "full_name, tax_id (10 цифр, рядок), phone, email, monthly_income (число), "
    "amount (число), term_months (ціле), purpose (consumer|auto|refinance). "
    "Не вигадуй значень; якщо поля немає — null."
)

ROUTER_SYSTEM = (
    "Ти Orchestrator кредитного конвеєра. За станом заявки обери НАСТУПНОГО agent'а. "
    "Порядок: Intake (поки не заповнені ПІБ, ІПН, телефон, дохід) → KYC (kyc_passed=null) → "
    "якщо kyc_passed=false — DONE → CreditHistory (credit_score=null) → "
    "Underwriter (decision=null) → DONE. "
    f"Відповідай ТІЛЬКИ одним словом з: {', '.join(ALLOWED_AGENTS)}."
)

# Вільний текст клієнта для кожного mock-кейсу (ІПН визначає mock-дані KYC/кредитного бюро)
LLM_CASES = {
    "CASE 1: happy path": "Мене звати Марія Коваленко, ІПН 1234567890, тел +380501234567, "
    "maria@example.com. Дохід 35000 грн/міс. Хочу 150000 грн на 24 місяці, споживчий.",
    "CASE 2: KYC fail": "Марія Коваленко, ІПН 5555555555, +380501234567, maria@example.com, "
    "дохід 35000 грн на місяць. Потрібно 150000 грн на 24 міс, споживчий кредит.",
    "CASE 3: grey zone": "Марія Коваленко, ІПН 9876543210, +380501234567, maria@example.com, "
    "заробляю 35000 грн/міс. Кредит 150000 грн на 24 місяці, споживчий.",
}


def _json_from(text: str) -> dict:
    import json

    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`").removeprefix("json").strip()
    return json.loads(t)


def _llm_intake(text: str) -> Application:
    from common.llm_gateway import chat

    r = chat([{"role": "system", "content": EXTRACT_SYSTEM}, {"role": "user", "content": text}])
    return _application_from_intake(_json_from(r.content))


def _state_brief(state: Application) -> str:
    a = state.applicant
    return (
        f"intake_complete={_intake_complete(state)}, kyc_passed={state.kyc_passed}, "
        f"credit_score={state.credit_score}, decision={state.decision}"
    )


def _llm_route(state: Application) -> str | None:
    """LLM обирає наступного agent'а; route() — еталон і fallback."""
    from common.llm_gateway import chat

    expected = route(state)
    r = chat(
        [
            {"role": "system", "content": ROUTER_SYSTEM},
            {"role": "user", "content": _state_brief(state)},
        ],
        temperature=0,
    )
    answer = r.content.strip().strip("`\"'. ")
    choice = None if answer == "DONE" else answer
    if answer not in ALLOWED_AGENTS:
        print(f"  [router] LLM повернув невідомого agent'а {answer!r} → fallback на route(): {expected}")
        return expected
    if choice != expected:
        print(f"  [router] ⚠ LLM: {choice}, route(): {expected} → беремо route()")
        return expected
    print(f"  [router] LLM = route() = {choice}")
    return choice


def run_flow_llm(initial: Application) -> Application:
    state = initial
    while True:
        next_agent = _llm_route(state)
        if next_agent is None:
            print(f"[Orchestrator] flow terminated · state.decision={state.decision}")
            return state
        print(f"[Orchestrator] → {next_agent}")
        response = AGENT_REGISTRY[next_agent](state, user_msg="")
        state = _apply_changes(state, response.data)
        print(f"  {response.agent}: {response.content}")
        if response.next_action == "escalate":
            print("[Orchestrator] escalation · flow terminated")
            return state


def _demo_llm() -> None:
    print("=" * 60)
    print("Loan Copilot · W1 Orchestrator · LLM на mock-кейсах")
    print("=" * 60)
    for name, text in LLM_CASES.items():
        print(f"\n--- {name} ---\nКлієнт: {text}")
        try:
            app = _llm_intake(text)
        except Exception as e:
            print(f"[Intake LLM] не вдалося отримати валідну заявку: {e}")
            continue
        print(f"[Intake LLM] → tax_id={app.applicant.tax_id}, income={app.applicant.monthly_income}, "
              f"amount={app.request.amount}, term={app.request.term_months}")
        final = run_flow_llm(app)
        print(f"Final: kyc_passed={final.kyc_passed} decision={final.decision} rate_apr={final.rate_apr}")


# ──────────────────────────────── demo ────────────────────────────────


def _demo() -> None:
    print("=" * 60)
    print("Loan Copilot · W1 Orchestrator demo")
    print("=" * 60)

    # Happy path
    print("\n--- CASE 1: happy path (score 720, KYC pass) ---")
    final, _ = run_flow(SAMPLE_APPLICATION)
    print(f"\nFinal: decision={final.decision} rate_apr={final.rate_apr}")

    # KYC fail
    print("\n" + "=" * 60)
    print("--- CASE 2: KYC fail (sanctions hit) ---")
    bad_kyc = SAMPLE_APPLICATION.model_copy(deep=True)
    bad_kyc.applicant.tax_id = "5555555555"
    final, _ = run_flow(bad_kyc)
    print(f"\nFinal: kyc_passed={final.kyc_passed} decision={final.decision}")

    # Decline
    print("\n" + "=" * 60)
    print("--- CASE 3: grey zone (score 580 → manual_review) ---")
    low = SAMPLE_APPLICATION.model_copy(deep=True)
    low.applicant.tax_id = "9876543210"
    final, _ = run_flow(low)
    print(f"\nFinal: decision={final.decision}")


if __name__ == "__main__":
    import sys

    if "--llm" in sys.argv:
        _demo_llm()
    elif "--live" in sys.argv:
        _live()
    else:
        _demo()
