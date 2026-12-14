"""
Analytics API endpoints and reproducible Synthetic Controlled Simulation Experiment.
"""

from fastapi import APIRouter, Depends, HTTPException, Body
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Dict, Any, Optional
import numpy as np

from ..services.analytics import get_analytics_service
from ..database import get_db
from ..config import get_action_cost

router = APIRouter(prefix="/analytics", tags=["analytics"])


class ExperimentRequest(BaseModel):
    cases_per_group: Optional[int] = None
    sample_size: Optional[int] = None
    seed: Optional[int] = None


@router.get("/overview")
def get_recovery_overview(db: Session = Depends(get_db)):
    """Get overall recovery analytics for dashboard from live database."""
    analytics_service = get_analytics_service()
    try:
        return analytics_service.get_recovery_overview()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/failure-reason")
def get_recovery_by_failure_reason(db: Session = Depends(get_db)):
    """Get recovery rate broken down by failure reason."""
    analytics_service = get_analytics_service()
    try:
        return analytics_service.get_recovery_by_failure_reason()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/intervention-performance")
def get_intervention_performance(db: Session = Depends(get_db)):
    """Get performance of different intervention types."""
    analytics_service = get_analytics_service()
    try:
        return analytics_service.get_intervention_performance()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/dashboard-feed")
def get_dashboard_feed(range_days: Optional[int] = None, db: Session = Depends(get_db)):
    """Get live DB time-series performance, recent AI/policy decisions, and recent cases."""
    analytics_service = get_analytics_service()
    try:
        return analytics_service.get_dashboard_feed(range_days=range_days)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def run_control_vs_ai_experiment(
    cases_per_group: int = 50,
    seed: int = 42,
) -> Dict[str, Any]:
    """
    Reproducible SYNTHETIC SIMULATION comparing Control (static naive retry)
    against Treatment (ReviveAI diagnosis -> calibrated ML -> EV -> policy guardrails -> verification)
    on the EXACT SAME underlying population of synthetic failed payment cases.
    """
    from ml.models.recovery_predictor import get_recovery_predictor

    if cases_per_group <= 0:
        raise ValueError("cases_per_group must be > 0")

    predictor = get_recovery_predictor()
    rng_pop = np.random.RandomState(seed)

    categories = [
        "insufficient_funds",
        "expired_card",
        "bank_outage",
        "authentication_failed",
        "technical_error",
    ]
    banks = ["HDFC", "ICICI", "SBI", "Axis", "Kotak"]
    methods = ["card", "upi", "netbanking", "wallet"]

    # Generate ONE deterministic base synthetic population of N failed payment cases
    cohort = []
    for idx in range(cases_per_group):
        amount = round(float(rng_pop.exponential(scale=2500, size=1)[0] + 300.0), 2)
        cat = str(rng_pop.choice(categories, p=[0.30, 0.22, 0.16, 0.16, 0.16]))
        bank = str(rng_pop.choice(banks))
        method = str(rng_pop.choice(methods, p=[0.45, 0.35, 0.15, 0.05]))
        opted_out = bool(rng_pop.rand() < 0.08)
        retry_count = int(rng_pop.choice([0, 1, 2, 3], p=[0.55, 0.25, 0.15, 0.05]))
        tenure_days = int(rng_pop.exponential(scale=180) + 15)
        prev_succ = int(rng_pop.poisson(lam=10))
        prev_fail = int(rng_pop.poisson(lam=2))
        bank_fail_rate = 0.65 if cat == "bank_outage" else 0.08

        # Pre-draw uniform outcome variates per case so both arms face identical underlying randomness
        u_outcome = float(rng_pop.rand())
        cohort.append({
            "case_idx": idx,
            "amount": amount,
            "failure_category": cat,
            "bank": bank,
            "payment_method": method,
            "opted_out": opted_out,
            "retry_count": retry_count,
            "tenure_days": tenure_days,
            "prev_succ": prev_succ,
            "prev_fail": prev_fail,
            "bank_fail_rate": bank_fail_rate,
            "u_outcome": u_outcome,
        })

    total_eligible = round(sum(c["amount"] for c in cohort), 2)

    def _simulated_ground_truth_prob(case: Dict[str, Any], action: str) -> float:
        """Independent synthetic outcome probability for a chosen action on this case."""
        fc = case["failure_category"]
        if action in ("stop", "escalate"):
            return 0.0
        if fc == "expired_card":
            return 0.80 if action == "generate_payment_link" else (0.35 if action == "send_notification" else 0.0)
        if fc == "bank_outage":
            if action == "wait":
                return 0.62
            if action == "generate_payment_link":
                return 0.55
            return 0.05
        if fc == "insufficient_funds":
            if action == "generate_payment_link":
                return 0.72
            if action == "retry":
                return 0.32
            return 0.40
        if fc == "authentication_failed":
            return 0.68 if action == "generate_payment_link" else (0.25 if action == "retry" else 0.45)
        if fc == "technical_error":
            return 0.65 if action in ("retry", "generate_payment_link") else 0.55
        return 0.30

    # 1. CONTROL ARM: Static naive retry on every case
    control_recovered_amount = 0.0
    control_recovered_count = 0
    control_cost = 0.0
    retry_cost = float(get_action_cost("retry"))

    for case in cohort:
        control_cost += retry_cost
        p_ctrl = _simulated_ground_truth_prob(case, "retry")
        if case["u_outcome"] < p_ctrl:
            control_recovered_amount += case["amount"]
            control_recovered_count += 1

    control_rate = (control_recovered_count / cases_per_group * 100.0) if cases_per_group > 0 else 0.0

    # 2. TREATMENT ARM (ReviveAI): Diagnosis -> Calibrated ML -> EV -> Policy Guardrails -> Verification
    ai_recovered_amount = 0.0
    ai_recovered_count = 0
    ai_action_cost = 0.0
    ai_policy_denials = 0
    ai_wait_decisions = 0
    ai_escalated_decisions = 0
    ai_stop_decisions = 0

    for case in cohort:
        context = {
            "amount": case["amount"],
            "payment_method": case["payment_method"],
            "bank": case["bank"],
            "failure_category": case["failure_category"] if case["failure_category"] != "bank_outage" else "bank_declined",
            "merchant_category": "ecommerce",
            "hour": 11,
            "day_of_week": 2,
            "retry_count": case["retry_count"],
            "time_since_failure": 20.0,
            "failure_streak": 1,
            "recent_bank_failure_rate": case["bank_fail_rate"],
            "customer": {
                "tenure_days": case["tenure_days"],
                "previous_successful_payments": case["prev_succ"],
                "previous_failed_payments": case["prev_fail"],
                "previous_recoveries": 1 if case["prev_succ"] > 5 else 0,
            },
        }
        ml_probs = predictor.predict_recovery_probabilities(context)
        candidates = [
            ("retry", max(float(ml_probs["retry_now"]["probability"]), float(ml_probs["retry_later"]["probability"]))),
            ("generate_payment_link", float(ml_probs["payment_link"]["probability"])),
            ("send_notification", float(ml_probs["notification"]["probability"])),
        ]
        # Rank by Expected Value
        candidates.sort(
            key=lambda item: (item[1] * case["amount"]) - float(get_action_cost(item[0])),
            reverse=True,
        )

        chosen_action = None
        fallback_action = "stop"
        for act_name, _ in candidates:
            # Apply deterministic policy rules on the synthetic case
            if case["opted_out"]:
                ai_policy_denials += 1
                fallback_action = "stop"
                continue
            if case["amount"] > 10000.0:
                ai_policy_denials += 1
                fallback_action = "escalate"
                continue
            if act_name == "retry" and case["failure_category"] == "bank_outage":
                ai_policy_denials += 1
                fallback_action = "wait"
                continue
            if act_name == "retry" and case["retry_count"] >= 3:
                ai_policy_denials += 1
                fallback_action = "stop"
                continue
            chosen_action = act_name
            break

        if chosen_action is None:
            chosen_action = fallback_action
            if chosen_action == "wait":
                ai_wait_decisions += 1
            elif chosen_action == "escalate":
                ai_escalated_decisions += 1
            elif chosen_action == "stop":
                ai_stop_decisions += 1

        cost = float(get_action_cost(chosen_action))
        ai_action_cost += cost
        p_ai = _simulated_ground_truth_prob(case, chosen_action)
        if case["u_outcome"] < p_ai:
            ai_recovered_amount += case["amount"]
            ai_recovered_count += 1

    ai_rate = (ai_recovered_count / cases_per_group * 100.0) if cases_per_group > 0 else 0.0
    recovery_lift = ai_rate - control_rate
    relative_lift = ((ai_rate - control_rate) / control_rate * 100.0) if control_rate > 0 else 0.0
    incremental_recovered = ai_recovered_amount - control_recovered_amount
    control_net = control_recovered_amount - control_cost
    ai_net = ai_recovered_amount - ai_action_cost
    net_incremental_recovery = ai_net - control_net

    control_cost_per_thousand = round((control_cost / control_recovered_amount * 1000.0), 2) if control_recovered_amount > 0 else None
    ai_cost_per_thousand = round((ai_action_cost / ai_recovered_amount * 1000.0), 2) if ai_recovered_amount > 0 else None

    return {
        "metadata": {
            "label": "Synthetic Controlled Simulation",
            "is_synthetic": True,
            "population": "Identical Synthetic Payment Cohort",
            "methodology": f"Paired replay on identical synthetic population (n={cases_per_group} cases evaluated under Control vs ReviveAI, seed={seed})",
            "seed": seed,
            "sample_size": cases_per_group,
            "sample_size_per_group": cases_per_group,
            "ml_model_trained": predictor.is_trained,
        },
        "control_group": {
            "strategy": "Static Naive Gateway Retry",
            "eligible_revenue": total_eligible,
            "recovered_revenue": round(control_recovered_amount, 2),
            "recovered_cases": control_recovered_count,
            "recovery_rate_percent": round(control_rate, 2),
            "action_cost": round(control_cost, 2),
            "net_recovered_revenue": round(control_net, 2),
            "cost_per_thousand_recovered": control_cost_per_thousand,
        },
        "ai_group": {
            "strategy": "ReviveAI Closed-Loop Pipeline",
            "eligible_revenue": total_eligible,
            "recovered_revenue": round(ai_recovered_amount, 2),
            "recovered_cases": ai_recovered_count,
            "recovery_rate_percent": round(ai_rate, 2),
            "action_cost": round(ai_action_cost, 2),
            "net_recovered_revenue": round(ai_net, 2),
            "cost_per_thousand_recovered": ai_cost_per_thousand,
            "policy_denials": ai_policy_denials,
            "wait_decisions": ai_wait_decisions,
            "escalated_decisions": ai_escalated_decisions,
            "stop_decisions": ai_stop_decisions,
        },
        "impact_metrics": {
            "recovery_lift_percent": round(recovery_lift, 2),
            "recovery_lift_percentage_points": round(recovery_lift, 2),
            "relative_lift_percent": round(relative_lift, 2),
            "incremental_revenue_recovered": round(incremental_recovered, 2),
            "net_incremental_revenue": round(net_incremental_recovery, 2),
            "ai_cost_per_rupee_recovered": round(ai_action_cost / ai_recovered_amount, 4) if ai_recovered_amount > 0 else None,
            "ai_cost_per_thousand_recovered": ai_cost_per_thousand,
        },
    }


@router.post("/experiment")
def run_experiment_endpoint(
    cases_per_group: int = 50,
    seed: int = 42,
    body: Optional[ExperimentRequest] = Body(default=None),
) -> Dict[str, Any]:
    """Run deterministic paired synthetic simulation: Control vs ReviveAI."""
    n = cases_per_group
    s = seed
    if isinstance(body, ExperimentRequest):
        if body.cases_per_group is not None:
            n = body.cases_per_group
        elif body.sample_size is not None:
            n = body.sample_size
        if body.seed is not None:
            s = body.seed
    return run_control_vs_ai_experiment(cases_per_group=n, seed=s)
