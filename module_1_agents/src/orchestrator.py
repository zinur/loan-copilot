"""Orchestrator · supervisor pattern · deterministic routing.

Містить 4 agent'и W1: Intake, KYC, CreditHistory, Underwriter.
ContractAgent + Compliance додаєте у вправі 06-exercise.

Запуск демо з моками:
    python -m module_1_agents.src.orchestrator

У цьому прикладі intake симулюється seed-даними (не REPL), щоб
побачити повний flow автоматично.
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
    _demo()
